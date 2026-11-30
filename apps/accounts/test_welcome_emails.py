"""Every new signup gets the welcome email sequence. E1 is queued at signup;
E2 to E6 follow from it (tasks.send_onboarding_sequence_emails)."""
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.signals import queue_welcome_email
from apps.accounts.test_welcome_flow import all_signups_get

QUEUE = 'apps.accounts.tasks.send_welcome_email_day_1.apply_async'


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class WelcomeEmailAtSignupTest(TestCase):
    def setUp(self):
        from django.core.cache import caches
        from apps.accounts.invite_models import SystemSettings
        row = SystemSettings.get_settings()
        row.invite_only_mode = False
        row.save()
        for cache in caches.all():
            cache.clear()

    def signup(self):
        with mock.patch(QUEUE) as queued:
            self.client.post(reverse('accounts:register'), {'email': 'new@example.com', 'password': 'a' * 12})
        return queued, User.objects.get(email='new@example.com')

    def test_signup_queues_the_welcome_email_once_five_minutes_out(self):
        queued, user = self.signup()
        queued.assert_called_once_with(args=[user.id], countdown=300)

    def test_both_arms_of_the_welcome_test_get_it(self):
        for arm, email in (('welcome', 'a@example.com'), ('control', 'b@example.com')):
            all_signups_get(arm).variants.update(weight=1)
            all_signups_get(arm)
            with mock.patch(QUEUE) as queued:
                self.client.post(reverse('accounts:register'), {'email': email, 'password': 'a' * 12})
                self.client.logout()
            self.assertEqual(queued.call_count, 1, arm)

    def test_not_queued_twice_for_a_member_who_already_has_it(self):
        user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        User.objects.filter(pk=user.pk).update(welcome_email_1_sent=timezone.now())
        user.refresh_from_db()
        with mock.patch(QUEUE) as queued:
            self.assertFalse(queue_welcome_email(user))
        queued.assert_not_called()

    def test_a_broker_outage_falls_back_to_sending_directly_and_never_raises(self):
        user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        with mock.patch(QUEUE, side_effect=RuntimeError('no broker')), \
                mock.patch('apps.accounts.signals._send_welcome_email_directly') as direct:
            self.assertTrue(queue_welcome_email(user))
        direct.assert_called_once_with(user)

    def test_finishing_the_old_wizard_still_queues_it(self):
        user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        with mock.patch(QUEUE) as queued:
            user.has_completed_onboarding = True
            user.save()
        queued.assert_called_once_with(args=[user.id], countdown=300)
