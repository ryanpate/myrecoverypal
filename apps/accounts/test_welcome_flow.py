"""The welcome_flow test: where a new signup lands, and what it records."""
from datetime import timedelta

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts import welcome
from apps.accounts.ab_testing import ABTest, ABTestAssignment, ABTestConversion
from apps.accounts.events import record_visit
from apps.accounts.models import FeatureEvent, User


def all_signups_get(variant_name):
    """Start the test with every new member going to one arm."""
    test = welcome.setup_test()
    test.variants.exclude(name=variant_name).update(weight=0)
    return test


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class SignupDestinationTest(TestCase):
    def setUp(self):
        from django.core.cache import caches
        from apps.accounts.invite_models import SystemSettings
        row = SystemSettings.get_settings()
        row.invite_only_mode = False      # the default is invite-only
        row.save()
        for cache in caches.all():        # signup is rate-limited per IP
            cache.clear()

    def signup(self, next_url=None):
        url = reverse('accounts:register')
        if next_url:
            self.client.get(url, {'next': next_url})
        return self.client.post(url, {'email': 'new@example.com', 'password': 'a' * 12})

    def test_welcome_arm_lands_on_the_welcome_screen(self):
        all_signups_get('welcome')
        self.assertRedirects(self.signup(), reverse('accounts:welcome'), fetch_redirect_response=False)

    def test_control_arm_lands_on_today(self):
        all_signups_get('control')
        self.assertRedirects(self.signup(), reverse('accounts:progress'), fetch_redirect_response=False)
        self.assertEqual(ABTestAssignment.objects.get().variant.name, 'control')

    def test_court_signup_keeps_its_destination_in_the_welcome_arm(self):
        all_signups_get('welcome')
        court_log = reverse('accounts:court_attendance_create')
        self.assertRedirects(self.signup(next_url=court_log), court_log, fetch_redirect_response=False)
        self.assertTrue(welcome.in_welcome_arm(User.objects.get(email='new@example.com')))

    def test_no_test_set_up_means_today_and_no_assignment(self):
        self.assertRedirects(self.signup(), reverse('accounts:progress'), fetch_redirect_response=False)
        self.assertEqual(ABTestAssignment.objects.count(), 0)

    def test_a_stopped_test_means_today(self):
        all_signups_get('welcome')
        ABTest.objects.filter(name=welcome.TEST_NAME).update(is_active=False)
        self.assertRedirects(self.signup(), reverse('accounts:progress'), fetch_redirect_response=False)


class ReturnVisitTest(TestCase):
    def setUp(self):
        all_signups_get('welcome')
        self.user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        welcome.variant_for(self.user)

    def joined(self, days_ago):
        User.objects.filter(pk=self.user.pk).update(date_joined=timezone.now() - timedelta(days=days_ago))
        self.user.refresh_from_db()

    def conversions(self):
        return sorted(ABTestConversion.objects.values_list('conversion_type', flat=True))

    def test_signup_day_visit_is_not_a_return(self):
        record_visit(self.user)
        self.assertEqual(self.conversions(), [])
        self.assertEqual(FeatureEvent.objects.filter(feature='visit').count(), 1)

    def test_day_1_return(self):
        self.joined(2)
        record_visit(self.user)
        self.assertEqual(self.conversions(), ['day_1_return'])

    def test_day_7_return_is_tracked_once(self):
        self.joined(8)
        record_visit(self.user)
        record_visit(self.user)
        self.assertEqual(self.conversions(), ['day_7_return'])

    def test_a_visit_on_day_5_or_day_20_is_neither(self):
        for days in (5, 20):
            self.joined(days)
            record_visit(self.user)
        self.assertEqual(self.conversions(), [])

    def test_member_outside_the_test_still_gets_a_visit_row(self):
        other = User.objects.create_user('Brave5678', 'b@example.com', 'pw')
        User.objects.filter(pk=other.pk).update(date_joined=timezone.now() - timedelta(days=8))
        record_visit(User.objects.get(pk=other.pk))
        self.assertEqual(self.conversions(), [])
        self.assertTrue(FeatureEvent.objects.filter(user=other, feature='visit').exists())

    def test_track_never_raises(self):
        self.assertFalse(welcome.track(None, 'first_pledge'))
        self.assertFalse(welcome.track(self.user, 'not_an_event'))


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class FirstActionsTest(TestCase):
    def setUp(self):
        all_signups_get('welcome')
        self.user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        welcome.variant_for(self.user)
        self.client.force_login(self.user)

    def test_first_pledge_is_tracked(self):
        self.client.post(reverse('accounts:pledge_today'))
        self.assertTrue(ABTestConversion.objects.filter(conversion_type='first_pledge').exists())

    def test_first_checkin_is_tracked(self):
        self.client.post(reverse('accounts:quick_checkin'), {'mood': 4, 'craving_level': 0})
        self.assertTrue(ABTestConversion.objects.filter(conversion_type='first_checkin').exists())
