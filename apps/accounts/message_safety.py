"""Scam protection for direct messages.

send_message_view calls check_outgoing() before saving anything. Weights,
phrases and limits are in message_safety_config.py; the review queue is
message_review_views.py.
"""
import re
from dataclasses import dataclass, field
from datetime import timedelta
from difflib import SequenceMatcher

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts import message_safety_config as config

_SIGNALS = {
    name: (weight, [re.compile(p, re.IGNORECASE) for p in patterns])
    for name, (weight, patterns) in config.SIGNALS.items()
}
_ILLNESS = [re.compile(p, re.IGNORECASE) for p in config.ILLNESS_PATTERNS]

DELIVER, HOLD, REFUSE = 'deliver', 'hold', 'refuse'


@dataclass
class ScoreResult:
    score: float
    signals: list = field(default_factory=list)


@dataclass
class Decision:
    action: str
    score: float = 0
    signals: list = field(default_factory=list)
    suspend: bool = False


def is_new_account(user):
    return user.date_joined >= timezone.now() - timedelta(days=config.NEW_ACCOUNT_DAYS)


def has_other_activity(user):
    from apps.accounts.models import DailyCheckIn, DailyPledge, SocialPost, SocialPostComment
    return (SocialPost.objects.filter(author=user).exists()
            or SocialPostComment.objects.filter(author=user).exists()
            or DailyCheckIn.objects.filter(user=user).exists()
            or DailyPledge.objects.filter(user=user).exists())


def score_message(sender, subject, body):
    """Content signals, weighted up for new accounts. Never looks at other messages."""
    text = f'{subject}\n{body}'[:config.MAX_SCORED_CHARS]
    signals, score = [], 0
    for name, (weight, patterns) in _SIGNALS.items():
        if any(p.search(text) for p in patterns):
            signals.append(name)
            score += weight
    if (any(s in signals for s in config.ILLNESS_NEEDS_ONE_OF)
            and any(p.search(text) for p in _ILLNESS)):
        signals.append('illness_with_money')
        score += config.ILLNESS_WITH_MONEY_WEIGHT

    if score and is_new_account(sender):
        signals.append('new_account')
        score *= config.NEW_ACCOUNT_MULTIPLIER
        if not has_other_activity(sender):
            signals.append('no_other_activity')
            score += config.NO_ACTIVITY_BONUS
    return ScoreResult(round(score, 1), signals)


def _pair(a, b):
    from apps.accounts.models import SupportMessage
    return SupportMessage.objects.filter(
        Q(sender=a, recipient=b) | Q(sender=b, recipient=a))


def new_conversation_limit_reached(sender, recipient):
    """True if a new account has already started today's quota of new conversations.

    Members they've exchanged messages with before don't count, and a reply to
    someone who wrote first is not a new conversation.
    """
    from apps.accounts.models import SupportMessage
    if not is_new_account(sender) or _pair(sender, recipient).exists():
        return False
    since = timezone.now() - timedelta(hours=24)
    recent = set(SupportMessage.objects.filter(sender=sender, created_at__gte=since)
                 .values_list('recipient_id', flat=True))
    started = 0
    for other_id in recent:
        first = (_pair(sender.pk, other_id).order_by('created_at', 'id')
                 .values('sender_id', 'created_at').first())
        if first['sender_id'] == sender.pk and first['created_at'] >= since:
            started += 1
    return started >= config.NEW_CONVERSATIONS_PER_DAY


def _normalise(text):
    text = text[:config.MAX_COMPARED_CHARS]
    return re.sub(r'[^a-z0-9]+', ' ', text.lower()).strip()


def is_duplicate_broadcast(sender, recipient, body):
    """True if this text already went to DUPLICATE_RECIPIENT_LIMIT other members recently."""
    from apps.accounts.models import SupportMessage
    text = _normalise(body)
    if len(text) < config.DUPLICATE_MIN_LENGTH:
        return False
    since = timezone.now() - timedelta(hours=config.DUPLICATE_WINDOW_HOURS)
    recent = (SupportMessage.objects.filter(sender=sender, created_at__gte=since)
              .exclude(recipient=recipient).values_list('recipient_id', 'message'))
    matched = {rid for rid, other in recent
               if SequenceMatcher(None, text, _normalise(other)).ratio()
               >= config.DUPLICATE_SIMILARITY}
    return len(matched) >= config.DUPLICATE_RECIPIENT_LIMIT


def is_suspended(user):
    from apps.accounts.models import MessagingSuspension
    return MessagingSuspension.objects.active().filter(user=user).exists()


def check_outgoing(sender, recipient, subject, body):
    """Decide what happens to a message before it is saved."""
    if sender.is_staff:
        return Decision(DELIVER)
    if new_conversation_limit_reached(sender, recipient):
        return Decision(REFUSE)

    result = score_message(sender, subject, body)
    signals, score = list(result.signals), result.score
    hold = score >= config.HOLD_SCORE
    suspended = is_suspended(sender)
    if suspended:
        signals.append(config.SUSPENDED_SIGNAL)
        hold = True
    if is_duplicate_broadcast(sender, recipient, body):
        signals.append(config.DUPLICATE_SIGNAL)
        hold = True
    suspend = (not suspended and score >= config.SUSPEND_SCORE
               and is_new_account(sender))
    return Decision(HOLD if hold else DELIVER, score, signals, suspend)


def notify_recipient(message):
    from apps.accounts.views import create_notification
    sender = message.sender
    create_notification(
        recipient=message.recipient,
        sender=sender,
        notification_type='message',
        title='New Message',
        message=f"You have a new message from {sender.get_full_name() or sender.username}",
        link='/accounts/messages/',
        content_object=message,
    )


def record_hold(message, decision):
    """Log an automatic hold, and suspend the sender if the decision says so."""
    from apps.accounts.models import MessageModerationLog, MessagingSuspension
    note = f'score {decision.score}: {", ".join(decision.signals)}'
    MessageModerationLog.objects.create(
        action='auto_hold', message=message, target_user=message.sender, note=note)
    if decision.suspend:
        MessagingSuspension.objects.create(
            user=message.sender, message=message, reason=f'Automatic: {note}'[:200])
        MessageModerationLog.objects.create(
            action='auto_suspend', message=message, target_user=message.sender, note=note)


# --- Staff actions (review queue) ---------------------------------------------------

def _log(action, moderator, message=None, user=None, note=''):
    from apps.accounts.models import MessageModerationLog
    MessageModerationLog.objects.create(
        action=action, moderator=moderator, message=message, target_user=user, note=note)


def lift_suspensions(user, moderator):
    from apps.accounts.models import MessagingSuspension
    for suspension in MessagingSuspension.objects.active().filter(user=user):
        suspension.lift(by=moderator)
        _log('lift_suspension', moderator, user=user)


@transaction.atomic
def approve(message, moderator):
    message.status = message.STATUS_DELIVERED
    message.save(update_fields=['status'])
    _log('approve', moderator, message, message.sender)
    lift_suspensions(message.sender, moderator)
    notify_recipient(message)


def reject(message, moderator):
    message.status = message.STATUS_REJECTED
    message.save(update_fields=['status'])
    _log('reject', moderator, message, message.sender)


def can_ban(moderator, sender):
    """Banning deactivates an account, so it needs permission to change users,
    and only a superuser can deactivate another staff account."""
    if not moderator.has_perm('accounts.change_user'):
        return False
    if (sender.is_staff or sender.is_superuser) and not moderator.is_superuser:
        return False
    return True


@transaction.atomic
def reject_and_ban(message, moderator, sender=None):
    """Reject the message (if it still exists) and deactivate the sender's account.

    Their other held messages are rejected too, so they don't linger in the queue.
    Callers check can_ban() first.
    """
    from apps.accounts.models import SupportMessage
    sender = sender or message.sender
    if not can_ban(moderator, sender):
        raise PermissionError('Not allowed to deactivate this account')
    if message is not None:
        message.status = message.STATUS_REJECTED
        message.save(update_fields=['status'])
    SupportMessage.objects.filter(sender=sender, status=SupportMessage.STATUS_HELD).update(
        status=SupportMessage.STATUS_REJECTED)
    sender.is_active = False
    sender.save(update_fields=['is_active'])
    _log('reject_ban', moderator, message, sender)
