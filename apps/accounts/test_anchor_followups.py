"""Fixes that came out of the Phase 3 review: the unlimited support
conversation is only for hard check-ins, the opener cannot hang, the card
offers one conversation, and the emailed note has its own off switch."""
import re
from datetime import date, datetime, timezone as dt_timezone
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts import coach_service
from apps.accounts.forms import UserProfileForm
from apps.accounts.models import (
    CoachMessage, DailyCheckIn, Notification, RecoveryCoachSession, User,
)
from apps.accounts.tasks import send_coach_followups

OPENER = 'apps.accounts.coach_service.generate_checkin_opener'


def _checkin(user, mood, craving, day=None):
    return DailyCheckIn.objects.create(user=user, date=day or timezone.localdate(), mood=mood,
                                       craving_level=craving, energy_level=3)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class SupportConversationIsForHardCheckinsTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        self.client.force_login(self.user)

    def start(self, checkin):
        return self.client.get(reverse('accounts:coach_start_from_checkin', args=[checkin.id]))

    @mock.patch(OPENER, return_value='I am here.')
    def test_an_okay_checkin_opens_the_ordinary_coach_not_an_unlimited_one(self, opener):
        response = self.start(_checkin(self.user, mood=4, craving=0))
        self.assertRedirects(response, reverse('accounts:recovery_coach'), fetch_redirect_response=False)
        self.assertFalse(RecoveryCoachSession.objects.filter(trigger='checkin_support').exists())
        opener.assert_not_called()

    @mock.patch(OPENER, return_value='I am here.')
    def test_a_conversation_already_open_stays_reachable_if_the_checkin_is_edited(self, _):
        checkin = _checkin(self.user, mood=1, craving=4)
        self.start(checkin)
        DailyCheckIn.objects.filter(id=checkin.id).update(mood=4, craving_level=0)
        self.start(checkin)
        session = RecoveryCoachSession.objects.get(trigger='checkin_support')
        self.assertTrue(session.is_active)

    def test_an_open_conversation_with_no_reply_from_anchor_still_gets_words(self):
        checkin = _checkin(self.user, mood=1, craving=4)
        RecoveryCoachSession.objects.create(user=self.user, trigger='checkin_support',
                                            triggering_checkin=checkin)
        data = self.client.post(reverse('accounts:coach_open_from_checkin', args=[checkin.id])).json()
        self.assertTrue(data['opener'].strip())


@override_settings(ANTHROPIC_API_KEY='test-key-not-real')
class OpenerCannotHangTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        self.checkin = _checkin(self.user, mood=1, craving=4)

    def test_the_call_has_a_short_time_limit_and_no_retries(self):
        with mock.patch('anthropic.Anthropic') as client:
            client.return_value.messages.create.return_value = mock.MagicMock(
                content=[mock.MagicMock(text='I saw your check-in.')])
            coach_service.generate_checkin_opener(self.user, self.checkin)
        kwargs = client.call_args.kwargs
        self.assertLessEqual(kwargs['timeout'], 15)
        self.assertEqual(kwargs['max_retries'], 0)

    def test_a_failing_call_gives_the_static_opener(self):
        with mock.patch('anthropic.Anthropic') as client:
            client.return_value.messages.create.side_effect = TimeoutError('slow')
            text = coach_service.generate_checkin_opener(self.user, self.checkin)
        self.assertIn("I'm here", text)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class InlineCardOffersOneConversationTest(TestCase):
    def test_the_full_conversation_link_waits_for_the_opener(self):
        """Tapped while the opener is still being written, it used to start a
        second conversation with a different opening message."""
        user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        self.client.force_login(user)
        html = self.client.get(reverse('accounts:progress')).content.decode()
        link = re.search(r'<a[^>]*id="anchorInlineFull"[^>]*>', html).group(0)
        self.assertIn(' hidden', link)
        script = html[html.index("getElementById('anchorInline')"):]
        script = script[:script.index('</script>')]
        self.assertEqual(script.count('full.hidden = false;'), 2)   # on the opener and on failure


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class SupportCounterIsNeverRedTest(TestCase):
    def test_free_no_limit_is_not_styled_as_used_up(self):
        user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        self.client.force_login(user)
        routine = RecoveryCoachSession.objects.create(user=user, is_active=False)
        for _ in range(3):                                  # the daily free limit is used up
            CoachMessage.objects.create(session=routine, role='user', content='hi')
        support = RecoveryCoachSession.objects.create(user=user, trigger='checkin_support', is_active=True)
        CoachMessage.objects.create(session=support, role='assistant', content='I am here.')
        html = self.client.get(reverse('accounts:recovery_coach')).content.decode()
        counter = re.search(r'<div class="([^"]*)" id="messagesCounter">', html).group(1)
        self.assertNotIn('counter-empty', counter)
        self.assertNotIn('counter-low', counter)


OCT_26 = date(2026, 10, 26)


@mock.patch('apps.accounts.coach_service.generate_followup_message', return_value='How are you today?')
class FollowupEmailStandsOnItsOwnTest(TestCase):
    SEND = 'apps.accounts.tasks.send_email'
    PUSH = 'apps.accounts.push_notifications.PushNotificationService._send_push'

    def setUp(self):
        self.user = User.objects.create_user('sam', 'sam@example.com', 'pw')
        self.user.timezone = 'America/Chicago'
        self.user.save()
        _checkin(self.user, mood=1, craving=4, day=OCT_26)

    def run_task(self):
        ten_am_central = datetime(2026, 10, 27, 15, 0, tzinfo=dt_timezone.utc)
        with mock.patch('django.utils.timezone.now', return_value=ten_am_central):
            send_coach_followups.apply()

    def test_a_failing_push_does_not_cost_the_member_the_email(self, _gen):
        with mock.patch(self.PUSH, side_effect=RuntimeError('push down')), \
                mock.patch(self.SEND, return_value=(True, None)) as send:
            self.run_task()
        send.assert_called_once()

    def test_an_email_that_was_not_accepted_is_logged(self, _gen):
        with mock.patch(self.PUSH), mock.patch(self.SEND, return_value=(False, 'Resend: 500')), \
                self.assertLogs('apps.accounts.tasks', level='ERROR') as logs:
            self.run_task()
        self.assertIn('Resend: 500', ' '.join(logs.output))

    def test_the_anchor_email_has_its_own_off_switch(self, _gen):
        self.user.anchor_followup_emails = False
        self.user.save()
        with mock.patch(self.PUSH) as push, mock.patch(self.SEND, return_value=(True, None)) as send:
            self.run_task()
        send.assert_not_called()
        push.assert_called_once()                           # everything else still arrives
        self.assertEqual(Notification.objects.filter(recipient=self.user,
                                                     notification_type='coach_followup').count(), 1)

    def test_the_email_names_the_setting_that_turns_it_off(self, _gen):
        with mock.patch(self.PUSH), mock.patch(self.SEND, return_value=(True, None)) as send:
            self.run_task()
        label = UserProfileForm.base_fields['anchor_followup_emails'].help_text
        self.assertTrue(label)
        for body in (send.call_args.kwargs['plain_message'], send.call_args.kwargs['html_message']):
            self.assertIn('Email me when Anchor leaves a note', body)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class AnchorEmailSettingTest(TestCase):
    def test_new_members_get_the_email_and_settings_shows_the_switch(self):
        user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        self.assertTrue(user.anchor_followup_emails)
        self.client.force_login(user)
        html = self.client.get(reverse('accounts:edit_profile')).content.decode()
        self.assertIn('name="anchor_followup_emails"', html)
        self.assertIn('Email me when Anchor leaves a note', html)
