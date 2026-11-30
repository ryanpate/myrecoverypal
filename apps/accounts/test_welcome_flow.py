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


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class WelcomeScreenTest(TestCase):
    def setUp(self):
        all_signups_get('welcome')
        self.user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        welcome.variant_for(self.user)
        self.client.force_login(self.user)
        self.url = reverse('accounts:welcome')

    def fresh(self):
        return User.objects.get(pk=self.user.pk)

    def conversions(self):
        return set(ABTestConversion.objects.values_list('conversion_type', flat=True))

    def test_page_offers_three_names_and_hides_the_site_chrome(self):
        response = self.client.get(self.url)
        self.assertEqual(len(response.context['suggestions']), 3)
        html = response.content.decode()
        self.assertIn('<body class="bare-page">', html)
        self.assertIn('What should we call you?', html)
        self.assertIn(reverse('core:crisis'), html)
        self.assertTrue(FeatureEvent.objects.filter(user=self.user, feature='welcome_shown').exists())

    def test_other_pages_keep_the_site_chrome(self):
        self.assertIn('<body>', self.client.get(reverse('accounts:progress')).content.decode())

    def test_saves_name_and_date(self):
        response = self.client.post(self.url, {'handle': 'SteadyHeron', 'sobriety_date': '2026-11-01'})
        self.assertRedirects(response, reverse('accounts:progress'), fetch_redirect_response=False)
        user = self.fresh()
        self.assertEqual((user.username, str(user.sobriety_date), str(user.recovery_start_date)),
                         ('SteadyHeron', '2026-11-01', '2026-11-01'))
        self.assertEqual(self.conversions(), {'chose_name', 'completed_onboarding'})
        # Finishing the screen must not switch on the welcome email sequence:
        # control members get none, so the arms would differ by six emails.
        self.assertFalse(user.has_completed_onboarding)
        self.assertIsNone(user.welcome_email_1_sent)
        self.assertRedirects(self.client.get(self.url), reverse('accounts:progress'), fetch_redirect_response=False)

    def test_bad_name_shows_the_message_and_keeps_what_was_typed(self):
        response = self.client.post(self.url, {'handle': 'a b', 'sobriety_date': '2026-11-01'})
        self.assertContains(response, 'Use letters, numbers and underscores only.')
        self.assertContains(response, 'value="2026-11-01"')
        self.assertContains(response, 'value="a b"')
        self.assertEqual(self.fresh().username, 'Friend1234')
        self.assertFalse(self.fresh().has_completed_onboarding)

    def test_enter_in_a_field_submits_the_main_button_not_starting_today(self):
        html = self.client.get(self.url).content.decode()
        start = html.index('class="welcome-form"')
        form = html[start:html.index('</form>', start)]
        submits = [tag for tag in form.split('<button')[1:] if 'type="submit"' in tag.split('>')[0]]
        self.assertIn('welcome-primary', submits[0])
        self.assertIn('type="button" class="welcome-secondary"', form)

    def test_a_carried_date_survives_a_stray_start_today(self):
        User.objects.filter(pk=self.user.pk).update(sobriety_date='2024-03-01')
        self.client.post(self.url, {'handle': 'SteadyHeron', 'sobriety_date': '2024-03-01', 'start_today': '1'})
        self.assertEqual(str(self.fresh().sobriety_date), '2024-03-01')

    def test_skip_ignores_the_fields_and_is_recorded(self):
        response = self.client.post(self.url, {'skip': '1', 'handle': 'SteadyHeron'})
        self.assertRedirects(response, reverse('accounts:progress'), fetch_redirect_response=False)
        self.assertEqual(self.fresh().username, 'Friend1234')
        self.assertTrue(FeatureEvent.objects.filter(feature='welcome_skipped').exists())
        self.assertEqual(self.conversions(), set())
        self.assertRedirects(self.client.get(self.url), reverse('accounts:progress'), fetch_redirect_response=False)

    def test_a_blank_form_counts_as_a_skip(self):
        self.client.post(self.url, {})
        self.assertTrue(FeatureEvent.objects.filter(feature='welcome_skipped').exists())

    def test_future_and_malformed_dates_are_ignored(self):
        future = (timezone.localdate() + timedelta(days=30)).isoformat()
        for raw in (future, 'not-a-date'):
            FeatureEvent.objects.all().delete()       # let the screen be used again
            self.client.post(self.url, {'sobriety_date': raw})
            self.assertIsNone(self.fresh().sobriety_date)

    def test_a_date_carried_from_the_calculator_is_prefilled(self):
        User.objects.filter(pk=self.user.pk).update(sobriety_date='2026-10-01')
        self.assertContains(self.client.get(self.url), 'value="2026-10-01"')

    def test_a_member_who_has_finished_goes_to_today(self):
        User.objects.filter(pk=self.user.pk).update(has_completed_onboarding=True)
        self.assertRedirects(self.client.get(self.url), reverse('accounts:progress'), fetch_redirect_response=False)

    def test_signed_out_visitor_is_sent_to_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_copy_makes_no_false_privacy_promise(self):
        html = self.client.get(self.url).content.decode()
        self.assertNotIn('real name', html)
        self.assertIn('Members can see your day count', html)

    def test_losing_a_race_for_a_name_is_a_message_not_an_error_page(self):
        from unittest import mock
        from django.db import IntegrityError
        with mock.patch.object(User, 'save', side_effect=IntegrityError):
            response = self.client.post(self.url, {'handle': 'SteadyHeron'})
        self.assertContains(response, 'That name is taken. Try another.')
