"""Scam protection for direct messages (apps/accounts/message_safety.py)."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.message_safety import score_message
from apps.accounts.message_safety_models import (
    MessageModerationLog, MessageReport, MessagingSuspension,
)
from apps.accounts.models import Notification, SocialPost, SupportMessage

User = get_user_model()

LUCY = (
    "Calvary greetings to you. Greetings in the name of our Lord Jesus Christ. "
    "My name is Lucy Reynolds, widow of the late Keith Reynolds. I am 62 and "
    "battling stage 4 breast cancer... With no children or relatives, I wish to "
    "entrust $5.2 million left to me by my husband to a worthy cause. Email is "
    "lucyreynoldsr@gmail.com God bless you."
)

NORMAL_MESSAGES = [
    "Praying for you today, my higher power got me through day 30",
    "Lost my job and money is tight but I'm still sober",
    "My mom has cancer and I'm scared I'll relapse",
]


def make_user(username, days_old=30, active=True):
    user = User.objects.create_user(username, f'{username}@example.com', 'pw-12345!')
    User.objects.filter(pk=user.pk).update(date_joined=timezone.now() - timedelta(days=days_old))
    user.refresh_from_db()
    if active:
        SocialPost.objects.create(author=user, content='Day by day.')
    return user


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class SafetyTestCase(TestCase):
    def send(self, sender, recipient, body, subject='Hello'):
        self.client.force_login(sender)
        return self.client.post(
            reverse('accounts:send_message', args=[recipient.username]),
            {'subject': subject, 'message': body})


class ScoringTest(TestCase):
    def test_lucy_scores_strong_signals(self):
        new = make_user('lucy', days_old=1, active=False)
        result = score_message(new, 'Hello', LUCY)
        self.assertGreaterEqual(result.score, 10)
        for signal in ('large_money', 'inheritance', 'illness_with_money', 'off_site_contact'):
            self.assertIn(signal, result.signals)

    def test_religious_language_alone_is_not_a_signal(self):
        new = make_user('newbie', days_old=1, active=False)
        for text in ['God bless you, I pray for you every day. Blessed to know you.',
                     'Thank you Lord Jesus, my higher power keeps me sober.']:
            self.assertEqual(score_message(new, 'Hi', text).score, 0, text)

    def test_normal_recovery_messages_score_zero_even_from_new_accounts(self):
        new = make_user('newbie', days_old=1, active=False)
        for text in NORMAL_MESSAGES:
            result = score_message(new, 'Hi', text)
            self.assertEqual(result.score, 0, (text, result.signals))

    def test_huge_messages_score_quickly(self):
        import time
        user = make_user('big', days_old=1, active=False)
        for text in ['a' * 200_000, '1' * 200_000, '$' + '1,' * 100_000, 'x.' * 100_000]:
            start = time.monotonic()
            score_message(user, 'Hi', text)
            self.assertLess(time.monotonic() - start, 1, text[:10])

    def test_new_account_weighs_more(self):
        old = make_user('old', days_old=90)
        new = make_user('new', days_old=1, active=False)
        text = 'Contact me on WhatsApp'
        self.assertGreater(score_message(new, 'Hi', text).score,
                           score_message(old, 'Hi', text).score)


class SendFlowTest(SafetyTestCase):
    def setUp(self):
        self.recipient = make_user('recipient')

    def test_lucy_message_is_held_and_new_sender_suspended(self):
        lucy = make_user('lucy', days_old=1, active=False)
        resp = self.send(lucy, self.recipient, LUCY)
        msg = SupportMessage.objects.get(sender=lucy)
        self.assertEqual(msg.status, SupportMessage.STATUS_HELD)
        self.assertTrue(MessagingSuspension.objects.active().filter(user=lucy).exists())
        self.assertFalse(Notification.objects.filter(recipient=self.recipient).exists())
        # Sender is told it's pending, not why
        page = self.client.get(resp.url, follow=True).content.decode()
        self.assertIn('pending review', page)
        self.assertNotIn('scam', page.lower())

    def test_lucy_message_from_established_account_is_held_without_suspension(self):
        lucy = make_user('lucy', days_old=200)
        self.send(lucy, self.recipient, LUCY)
        self.assertEqual(SupportMessage.objects.get(sender=lucy).status, SupportMessage.STATUS_HELD)
        self.assertFalse(MessagingSuspension.objects.active().filter(user=lucy).exists())

    def test_padding_does_not_hide_a_scam(self):
        lucy = make_user('lucy', days_old=1, active=False)
        self.send(lucy, self.recipient, 'Hello friend. ' * 600 + LUCY)
        self.assertEqual(SupportMessage.objects.get(sender=lucy).status, SupportMessage.STATUS_HELD)

    def test_messages_over_the_length_cap_are_refused(self):
        from apps.accounts import message_safety_config as config
        from apps.accounts.forms import SupportMessageForm
        sender = make_user('chatty')
        self.send(sender, self.recipient, 'a' * (config.MAX_MESSAGE_CHARS + 1))
        self.assertFalse(SupportMessage.objects.filter(sender=sender).exists())
        self.assertEqual(SupportMessageForm.base_fields['message'].max_length,
                         config.MAX_MESSAGE_CHARS)

    def test_held_message_is_hidden_from_recipient(self):
        lucy = make_user('lucy', days_old=1, active=False)
        self.send(lucy, self.recipient, LUCY)
        self.client.force_login(self.recipient)
        html = self.client.get(reverse('accounts:messages')).content.decode()
        self.assertNotIn('Lucy Reynolds', html)
        self.assertFalse(self.recipient.has_unread_messages)

    def test_sender_sees_held_message_as_pending(self):
        lucy = make_user('lucy', days_old=1, active=False)
        self.send(lucy, self.recipient, LUCY)
        html = self.client.get(reverse('accounts:messages') + '?filter=sent').content.decode()
        self.assertIn('Pending review', html)

    def test_sender_cannot_delete_held_message(self):
        lucy = make_user('lucy', days_old=1, active=False)
        self.send(lucy, self.recipient, LUCY)
        msg = SupportMessage.objects.get(sender=lucy)
        resp = self.client.post(reverse('accounts:delete_message', args=[msg.id]))
        self.assertEqual(resp.status_code, 403)
        self.assertTrue(SupportMessage.objects.filter(pk=msg.pk).exists())

    def test_normal_messages_are_delivered_from_new_accounts(self):
        sender = make_user('newbie', days_old=1, active=False)
        for text in NORMAL_MESSAGES:
            self.send(sender, self.recipient, text)
        sent = SupportMessage.objects.filter(sender=sender)
        self.assertEqual(sent.count(), 3)
        self.assertTrue(all(m.status == SupportMessage.STATUS_DELIVERED for m in sent))
        self.assertEqual(Notification.objects.filter(recipient=self.recipient).count(), 3)

    def test_suspended_sender_messages_are_held(self):
        sender = make_user('sus', days_old=1, active=False)
        MessagingSuspension.objects.create(user=sender, reason='test')
        self.send(sender, self.recipient, 'Hi there, how are you doing today?')
        self.assertEqual(SupportMessage.objects.get(sender=sender).status, SupportMessage.STATUS_HELD)

    def test_staff_are_never_held(self):
        staff = make_user('staffer', days_old=1, active=False)
        staff.is_staff = True
        staff.save()
        self.send(staff, self.recipient, LUCY)
        self.assertEqual(SupportMessage.objects.get(sender=staff).status, SupportMessage.STATUS_DELIVERED)


class RateLimitTest(SafetyTestCase):
    def setUp(self):
        self.others = [make_user(f'member{i}') for i in range(7)]

    def test_new_account_limited_to_five_new_conversations_a_day(self):
        sender = make_user('newbie', days_old=2)
        for i, other in enumerate(self.others[:5]):
            self.send(sender, other, f'Hi {i}, glad you are here. Unique note number {i}.')
        self.assertEqual(SupportMessage.objects.filter(sender=sender).count(), 5)
        resp = self.send(sender, self.others[5], 'Hi six, glad you are here too.')
        self.assertEqual(resp.status_code, 200)  # form re-rendered with an error
        self.assertIn('limit for starting new conversations', resp.content.decode())
        self.assertEqual(SupportMessage.objects.filter(sender=sender).count(), 5)

    def test_existing_conversations_do_not_count(self):
        sender = make_user('newbie', days_old=2)
        for i, other in enumerate(self.others[:5]):
            self.send(sender, other, f'First note {i} to say hello and welcome.')
        # More messages to the same five members are fine
        self.send(sender, self.others[0], 'Following up on our chat yesterday.')
        self.assertEqual(SupportMessage.objects.filter(sender=sender).count(), 6)

    def test_replying_to_someone_who_wrote_first_is_not_a_new_conversation(self):
        sender = make_user('newbie', days_old=2)
        for i, other in enumerate(self.others[:5]):
            self.send(sender, other, f'Hello number {i}, nice to meet you here.')
        SupportMessage.objects.create(sender=self.others[6], recipient=sender,
                                      subject='Hey', message='Welcome!')
        self.send(sender, self.others[6], 'Thanks for the welcome!')
        self.assertTrue(SupportMessage.objects.filter(sender=sender, recipient=self.others[6]).exists())

    def test_established_accounts_are_not_limited(self):
        sender = make_user('veteran', days_old=60)
        for i, other in enumerate(self.others):
            self.send(sender, other, f'Hello friend {i}, checking in on you this week.')
        self.assertEqual(SupportMessage.objects.filter(sender=sender).count(), 7)


class DuplicateTest(SafetyTestCase):
    def setUp(self):
        self.others = [make_user(f'member{i}') for i in range(4)]

    def test_same_message_to_several_members_is_held(self):
        sender = make_user('veteran', days_old=60)
        text = 'Hello dear friend, I have an important opportunity to share with you today.'
        for other in self.others[:2]:
            self.send(sender, other, text)
        self.send(sender, self.others[2], text)
        self.send(sender, self.others[3], text.replace('today', 'this week') + '!')
        statuses = list(SupportMessage.objects.filter(sender=sender)
                        .order_by('created_at', 'id').values_list('status', flat=True))
        self.assertEqual(statuses, ['delivered', 'delivered', 'held', 'held'])
        held = SupportMessage.objects.filter(sender=sender, status='held').first()
        self.assertIn('duplicate_broadcast', held.scam_signals)

    def test_short_common_messages_are_not_duplicates(self):
        sender = make_user('veteran', days_old=60)
        for other in self.others:
            self.send(sender, other, 'Welcome to the community!')
        self.assertFalse(SupportMessage.objects.filter(sender=sender, status='held').exists())

    def test_same_message_to_same_member_is_not_a_broadcast(self):
        sender = make_user('veteran', days_old=60)
        text = 'Hello dear friend, I have an important thought to share with you today.'
        for _ in range(4):
            self.send(sender, self.others[0], text)
        self.assertFalse(SupportMessage.objects.filter(sender=sender, status='held').exists())


class ReportTest(SafetyTestCase):
    def setUp(self):
        self.sender = make_user('sender')
        self.recipient = make_user('recipient')
        self.msg = SupportMessage.objects.create(
            sender=self.sender, recipient=self.recipient, subject='Hi', message='Send me money')

    def test_recipient_can_report(self):
        self.client.force_login(self.recipient)
        resp = self.client.post(reverse('accounts:report_message', args=[self.msg.id]))
        self.assertEqual(resp.status_code, 200)
        report = MessageReport.objects.get()
        self.assertEqual(report.sender, self.sender)
        self.assertEqual(report.body, 'Send me money')
        self.assertTrue(MessageModerationLog.objects.filter(action='report').exists())

    def test_others_cannot_report(self):
        self.client.force_login(self.sender)
        resp = self.client.post(reverse('accounts:report_message', args=[self.msg.id]))
        self.assertEqual(resp.status_code, 404)
        self.assertFalse(MessageReport.objects.exists())

    def test_report_survives_recipient_deleting_the_message(self):
        self.client.force_login(self.recipient)
        self.client.post(reverse('accounts:report_message', args=[self.msg.id]))
        self.client.post(reverse('accounts:delete_message', args=[self.msg.id]))
        report = MessageReport.objects.get()
        self.assertIsNone(report.message)
        self.assertEqual(report.body, 'Send me money')

    def test_messages_page_has_notice_and_report_button(self):
        self.client.force_login(self.recipient)
        html = self.client.get(reverse('accounts:messages')).content.decode()
        self.assertIn('MyRecoveryPal staff will never ask you for money, bank details, '
                      'or personal information by message. Report anything suspicious.', html)
        self.assertIn(f'data-report-url="{reverse("accounts:report_message", args=[self.msg.id])}"', html)

    def test_send_page_has_notice(self):
        self.client.force_login(self.recipient)
        html = self.client.get(reverse('accounts:send_message', args=['sender'])).content.decode()
        self.assertIn('MyRecoveryPal staff will never ask you for money', html)


class ReviewQueueTest(SafetyTestCase):
    def setUp(self):
        self.admin = make_user('admin')
        self.admin.is_staff = True
        self.admin.is_superuser = True
        self.admin.save()
        self.recipient = make_user('recipient')
        self.lucy = make_user('lucy', days_old=1, active=False)
        self.send(self.lucy, self.recipient, LUCY)
        self.msg = SupportMessage.objects.get(sender=self.lucy)
        self.client.force_login(self.admin)

    def act(self, action):
        return self.client.post(reverse('admin_message_review_action', args=[self.msg.id, action]))

    def test_queue_is_staff_only(self):
        self.client.force_login(self.recipient)
        resp = self.client.get(reverse('admin_message_review'))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.act('approve').status_code, 302)
        self.msg.refresh_from_db()
        self.assertEqual(self.msg.status, 'held')

    def test_queue_lists_held_messages_with_details(self):
        html = self.client.get(reverse('admin_message_review')).content.decode()
        self.assertIn('lucy', html)
        self.assertIn('recipient', html)
        self.assertIn('inheritance', html)
        self.assertIn(str(self.msg.scam_score), html)
        self.assertIn('Account age', html)

    def test_approve_delivers_and_lifts_suspension(self):
        self.act('approve')
        self.msg.refresh_from_db()
        self.assertEqual(self.msg.status, 'delivered')
        self.assertTrue(Notification.objects.filter(recipient=self.recipient).exists())
        self.assertFalse(MessagingSuspension.objects.active().filter(user=self.lucy).exists())
        self.assertTrue(MessageModerationLog.objects.filter(action='approve', moderator=self.admin).exists())

    def test_reject_keeps_message(self):
        self.act('reject')
        self.msg.refresh_from_db()
        self.assertEqual(self.msg.status, 'rejected')
        self.assertTrue(MessageModerationLog.objects.filter(action='reject').exists())

    def test_reject_and_ban_deactivates_sender(self):
        self.act('reject_ban')
        self.msg.refresh_from_db()
        self.lucy.refresh_from_db()
        self.assertEqual(self.msg.status, 'rejected')
        self.assertFalse(self.lucy.is_active)
        self.assertTrue(MessageModerationLog.objects.filter(action='reject_ban').exists())

    def test_report_actions(self):
        good = make_user('good')
        msg = SupportMessage.objects.create(sender=good, recipient=self.recipient,
                                            subject='Hi', message='hello')
        report = MessageReport.objects.create(message=msg, reporter=self.recipient)
        html = self.client.get(reverse('admin_message_review')).content.decode()
        self.assertIn('Reported', html)
        self.client.post(reverse('admin_report_action', args=[report.id, 'dismiss']))
        report.refresh_from_db()
        self.assertEqual(report.status, 'dismissed')
        report2 = MessageReport.objects.create(message=msg, reporter=self.admin)
        self.client.post(reverse('admin_report_action', args=[report2.id, 'reject_ban']))
        msg.refresh_from_db()
        good.refresh_from_db()
        self.assertEqual(msg.status, 'rejected')
        self.assertFalse(good.is_active)

    def test_lift_suspension(self):
        suspension = MessagingSuspension.objects.active().get(user=self.lucy)
        self.client.post(reverse('admin_lift_suspension', args=[suspension.id]))
        self.assertFalse(MessagingSuspension.objects.active().filter(user=self.lucy).exists())
        self.assertTrue(MessageModerationLog.objects.filter(action='lift_suspension').exists())

    def test_staff_without_user_permission_cannot_ban(self):
        mod = make_user('mod')
        mod.is_staff = True
        mod.save()
        self.client.force_login(mod)
        self.act('reject_ban')
        self.lucy.refresh_from_db()
        self.msg.refresh_from_db()
        self.assertTrue(self.lucy.is_active)
        self.assertEqual(self.msg.status, 'held')

    def test_only_superuser_can_ban_staff(self):
        from django.contrib.auth.models import Permission
        mod = make_user('mod')
        mod.is_staff = True
        mod.save()
        mod.user_permissions.add(Permission.objects.get(codename='change_user'))
        other_staff = make_user('otherstaff')
        other_staff.is_staff = True
        other_staff.save()
        msg = SupportMessage.objects.create(sender=other_staff, recipient=self.recipient,
                                            subject='Hi', message='hello')
        report = MessageReport.objects.create(message=msg, reporter=self.recipient)
        self.client.force_login(mod)
        self.client.post(reverse('admin_report_action', args=[report.id, 'reject_ban']))
        other_staff.refresh_from_db()
        self.assertTrue(other_staff.is_active)
        # The same moderator can ban an ordinary member
        self.act('reject_ban')
        self.lucy.refresh_from_db()
        self.assertFalse(self.lucy.is_active)

    def test_auto_actions_are_logged(self):
        self.assertTrue(MessageModerationLog.objects.filter(action='auto_hold', moderator=None).exists())
        self.assertTrue(MessageModerationLog.objects.filter(action='auto_suspend').exists())
