"""Anchor replies in place after a hard check-in, free and unlimited, and the
chat page never counts or sells inside a support conversation."""
import re
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import (
    CoachMessage, DailyCheckIn, FeatureEvent, RecoveryCoachSession, User,
)

OPENER = 'apps.accounts.coach_service.generate_checkin_opener'
REPLY = 'apps.accounts.coach_service.send_coach_message'


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class AnchorInlineTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        self.client.force_login(self.user)
        today = timezone.localdate()
        self.hard = DailyCheckIn.objects.create(user=self.user, date=today, mood=1,
                                                craving_level=4, energy_level=2)
        self.okay = DailyCheckIn.objects.create(user=self.user, date=today - timezone.timedelta(days=1),
                                                mood=4, craving_level=0, energy_level=3)

    def open_url(self, checkin=None):
        return reverse('accounts:coach_open_from_checkin', args=[(checkin or self.hard).id])

    @mock.patch(OPENER, return_value='I saw your check-in. I am here.')
    def test_open_creates_one_free_session_with_the_opener(self, _):
        first, second = self.client.post(self.open_url()).json(), self.client.post(self.open_url()).json()
        self.assertEqual(first['opener'], 'I saw your check-in. I am here.')
        self.assertEqual(first['session_id'], second['session_id'])
        self.assertEqual(first['send_url'], reverse('accounts:coach_send_message'))
        self.assertEqual(RecoveryCoachSession.objects.filter(trigger='checkin_support').count(), 1)
        self.assertEqual(CoachMessage.objects.filter(role='assistant').count(), 1)

    def test_api_failure_still_returns_the_static_opener(self):
        with self.settings(ANTHROPIC_API_KEY=''):
            data = self.client.post(self.open_url()).json()
        self.assertIn("I'm here", data['opener'])

    @mock.patch(OPENER, return_value='I am here.')
    @mock.patch(REPLY, return_value=('That makes sense.', None))
    def test_replies_are_never_capped_for_a_free_member(self, _reply, _opener):
        session_id = self.client.post(self.open_url()).json()['session_id']
        for _ in range(5):
            response = self.client.post(reverse('accounts:coach_send_message'),
                                        {'session_id': session_id, 'message': 'still here'})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['response'], 'That makes sense.')
        self.assertFalse(FeatureEvent.objects.filter(feature='anchor_cap_hit').exists())

    def test_someone_elses_checkin_is_a_404(self):
        other = User.objects.create_user('Brave5678', 'b@example.com', 'pw')
        self.client.force_login(other)
        self.assertEqual(self.client.post(self.open_url()).status_code, 404)

    def test_okay_checkin_does_not_open_a_session(self):
        self.assertEqual(self.client.post(self.open_url(self.okay)).status_code, 400)
        self.assertEqual(RecoveryCoachSession.objects.count(), 0)

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get(self.open_url()).status_code, 405)

    def test_quick_checkin_tells_the_page_where_to_open_anchor(self):
        DailyCheckIn.objects.all().delete()
        data = self.client.post(reverse('accounts:quick_checkin'), {'mood': 1, 'craving_level': 4}).json()
        self.assertEqual(data['coach_open_url'], self.open_url(DailyCheckIn.objects.get()))

    def test_today_carries_the_inline_card(self):
        html = self.client.get(reverse('accounts:progress')).content.decode()
        card = html[html.index('id="anchorInline"'):]
        for text in ('Anchor is reading your check-in', 'Send to Anchor', 'Open the full conversation',
                     'Anchor is an AI, not a counselor. In crisis, call or text 988.'):
            self.assertIn(text, card[:3500], text)
        self.assertNotIn(reverse('accounts:pricing'), card[:3500])

    def test_full_checkin_confirmation_opens_anchor_in_place(self):
        html = self.client.get(f"{reverse('accounts:checkin_confirmation')}?checkin={self.hard.id}").content.decode()
        self.assertIn(f'data-open-url="{self.open_url()}"', html)
        self.assertIn('data-autoload="1"', html)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class AnchorPageInASupportSessionTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        self.client.force_login(self.user)

    def page(self, trigger):
        RecoveryCoachSession.objects.filter(user=self.user).update(is_active=False)
        session = RecoveryCoachSession.objects.create(user=self.user, trigger=trigger, is_active=True)
        CoachMessage.objects.create(session=session, role='assistant', content='I am here.')
        return self.client.get(reverse('accounts:recovery_coach')).content.decode()

    def test_no_counter_or_upgrade_talk_in_a_support_session(self):
        routine = RecoveryCoachSession.objects.create(user=self.user)
        for _ in range(3):                                  # the daily free limit is used up
            CoachMessage.objects.create(session=routine, role='user', content='hi')
        for trigger in ('checkin_support', 'sos', 'followup'):
            html = self.page(trigger)
            self.assertIn('var isSupport = true;', html, trigger)
            self.assertEqual(re.findall(r'class="counter-short">([^<]*)<', html), ['Free, no limit'], trigger)
            label = html[html.index('id="remainingLabel"'):].split('</span>')[0]
            self.assertIn('No message limit in this conversation', label, trigger)
            self.assertNotIn('left today', label, trigger)
            self.assertNotIn("You've used all 3 free messages today", html, trigger)

    def test_a_routine_session_still_shows_the_counter(self):
        html = self.page('manual')
        self.assertIn('var isSupport = false;', html)
        self.assertEqual(re.findall(r'class="counter-short">([^<]*)<', html), ['3 left today'])

    def test_the_ai_notice_shows_in_every_conversation_and_no_modal_opens_by_itself(self):
        html = self.page('checkin_support')
        self.assertIn('class="anchor-notice"', html)
        self.assertNotIn("getItem('anchor_disclaimer_accepted')", html)

    def test_the_crisis_notice_stays_above_the_scrolling_thread(self):
        """Inside the scrolling thread it leaves the screen after two replies."""
        html = self.page('checkin_support')
        self.assertLess(html.index('class="anchor-notice"'), html.index('id="chatMessages"'))


@override_settings(ANTHROPIC_API_KEY='test-key-not-real')
class ReplyInAConversationAnchorOpenedTest(TestCase):
    """Anchor speaks first in check-in, SOS and follow-up conversations; the
    API needs the member's turn first and should see their message once."""

    def sent(self, session, text):
        from apps.accounts import coach_service
        with mock.patch('anthropic.Anthropic') as client:
            create = client.return_value.messages.create
            create.return_value = mock.MagicMock(content=[mock.MagicMock(text='I hear you.')])
            reply, error = coach_service.send_coach_message(session.user, session, text)
        self.assertEqual((reply, error), ('I hear you.', None))
        return create.call_args.kwargs['messages']

    def test_history_starts_with_a_user_turn_and_keeps_anchors_opener(self):
        user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        session = RecoveryCoachSession.objects.create(user=user, trigger='checkin_support')
        CoachMessage.objects.create(session=session, role='assistant', content='I saw your check-in.')
        CoachMessage.objects.create(session=session, role='user', content='Rough night.')  # as the view saves it
        messages = self.sent(session, 'Rough night.')
        self.assertEqual(messages[0]['role'], 'user')
        self.assertIn({'role': 'assistant', 'content': 'I saw your check-in.'}, messages)
        self.assertEqual(messages[-1], {'role': 'user', 'content': 'Rough night.'})
        self.assertEqual([m['content'] for m in messages].count('Rough night.'), 1)

    def test_a_long_conversation_whose_window_starts_mid_exchange(self):
        user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        session = RecoveryCoachSession.objects.create(user=user)
        for i in range(15):                                 # the free window keeps the last 10
            CoachMessage.objects.create(session=session, role='assistant' if i % 2 else 'user',
                                        content=f'message {i}')
        messages = self.sent(session, 'hello')
        self.assertEqual(messages[0]['role'], 'user')
        self.assertEqual(messages[-1], {'role': 'user', 'content': 'hello'})


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class InlineCardFailureCopyTest(TestCase):
    def test_a_message_that_did_not_send_is_not_called_saved(self):
        user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        self.client.force_login(user)
        html = self.client.get(reverse('accounts:progress')).content.decode()
        script = html[html.index("getElementById('anchorInline')"):]
        script = script[:script.index('</script>')]
        self.assertIn("That didn't send", script)
        self.assertIn('input.value = text;', script)        # the words go back in the box
        self.assertIn('res.status === 500', script)         # "saved" only when the server kept it
