from celery import shared_task
from django.db import OperationalError
from django.template.loader import render_to_string
from django.utils.html import strip_tags, escape
from django.utils import timezone
from django.conf import settings
from datetime import timedelta
import logging
import time

from .email_service import send_email

logger = logging.getLogger(__name__)


# ========================================
# Onboarding Email Sequence (E1 immediate, E2-E6 drip)
# ========================================

@shared_task(bind=True, max_retries=3)
def send_welcome_email_day_1(self, user_id):
    """
    Welcome email sent immediately after registration.
    Welcomes user and encourages profile completion.
    """
    from .models import User

    try:
        user = User.objects.get(id=user_id)

        # Skip if user disabled email notifications
        if not user.email_notifications:
            logger.info(f"Skipping welcome email for user {user.pk} - notifications disabled")
            return False

        # Skip if already sent
        if user.welcome_email_1_sent:
            logger.info(f"Welcome email 1 already sent to user {user.pk}")
            return False

        from .email_sequences import marketing_unsubscribe_url

        site_url = getattr(settings, 'SITE_URL', 'https://myrecoverypal.com')

        html_message = render_to_string('emails/onboarding_1.html', {
            'user': user,
            'site_url': site_url,
            'current_year': timezone.now().year,
            'unsubscribe_url': marketing_unsubscribe_url(user),
        })
        plain_message = strip_tags(html_message)

        success, error = send_email(
            subject="Welcome in. You're a founding member. 💙",
            plain_message=plain_message,
            html_message=html_message,
            recipient_email=user.email,
        )

        if not success:
            raise Exception(f"Failed to send welcome email to user {user.pk}: {error}")

        user.welcome_email_1_sent = timezone.now()
        user.save(update_fields=['welcome_email_1_sent'])

        logger.info(f"Welcome email Day 1 sent to user {user.pk}")
        return True

    except User.DoesNotExist:
        logger.error(f"User {user_id} does not exist")
        return False
    except Exception as e:
        logger.error(f"Error sending welcome email Day 1: {e}")
        raise self.retry(exc=e, countdown=60)


@shared_task(bind=True, max_retries=3)
def send_onboarding_sequence_emails(self):
    """
    Daily driver for onboarding emails E2-E6 (days 1/3/6/9/14 after signup).

    Per user, sends only the latest due unsent email and stamps earlier
    missed ones as skipped. Users who complete all three activation actions
    (streak + journal + community action) exit the sequence early. Users
    with a crisis-triggered coach session in the last 48h are deferred to
    the next run — never emailed mid-crisis.
    """
    from .models import User
    from .email_sequences import (
        ONBOARDING_EMAILS, is_activated, is_crisis_suppressed,
        has_started_streak, marketing_unsubscribe_url,
    )

    now = timezone.now()
    site_url = getattr(settings, 'SITE_URL', 'https://myrecoverypal.com')

    users = User.objects.filter(
        is_active=True,
        email_notifications=True,
        marketing_emails_enabled=True,
        welcome_email_1_sent__isnull=False,
        onboarding_email_6_sent__isnull=True,
        # Anchor the candidate window to E1 send (onboarding completion),
        # not date_joined, so a slow onboarder still gets the full sequence.
        welcome_email_1_sent__gte=now - timedelta(days=25),
    )

    sent_count = 0
    skipped_count = 0
    exited_count = 0

    for user in users:
        try:
            if is_crisis_suppressed(user):
                skipped_count += 1
                continue

            remaining = [e for e in ONBOARDING_EMAILS
                         if getattr(user, e['field']) is None]

            if is_activated(user):
                # Sequence goal reached - close out without sending.
                for email in remaining:
                    setattr(user, email['field'], now)
                user.save(update_fields=[e['field'] for e in remaining])
                exited_count += 1
                continue

            # Drip is anchored to when the welcome email went out (onboarding
            # completion), not date_joined, so slow onboarders still get the
            # full 14-day sequence.
            days = (now - user.welcome_email_1_sent).days
            due = [e for e in remaining if days >= e['day']]
            if not due:
                continue

            email = due[-1]
            stamped_fields = []
            # Stamp earlier missed emails as skipped rather than blasting them.
            for missed in due[:-1]:
                setattr(user, missed['field'], now)
                stamped_fields.append(missed['field'])

            if email['skip'] and email['skip'](user):
                setattr(user, email['field'], now)
                stamped_fields.append(email['field'])
                user.save(update_fields=stamped_fields)
                skipped_count += 1
                continue

            context = {
                'user': user,
                'site_url': site_url,
                'current_year': now.year,
                'unsubscribe_url': marketing_unsubscribe_url(user),
            }
            if email['number'] == 5:
                context['streak'] = user.get_checkin_streak()
                context['has_streak'] = has_started_streak(user)

            html_message = render_to_string(email['template'], context)
            plain_message = strip_tags(html_message)

            success, error = send_email(
                subject=email['subject'],
                plain_message=plain_message,
                html_message=html_message,
                recipient_email=user.email,
            )
            if not success:
                raise Exception(f"send failed: {error}")

            setattr(user, email['field'], now)
            stamped_fields.append(email['field'])
            user.save(update_fields=stamped_fields)
            sent_count += 1

            time.sleep(0.5)

        except Exception as e:
            logger.error(f"Error in onboarding sequence for user {user.pk}: {e}")

    logger.info(
        f"Onboarding sequence: sent={sent_count}, skipped={skipped_count}, "
        f"exited={exited_count}")
    return {'sent': sent_count, 'skipped': skipped_count, 'exited': exited_count}


@shared_task(bind=True, max_retries=3)
def send_reengagement_emails(self):
    """
    Daily driver for the re-engagement sequence (R1/R2/R3 at days 0/5/12
    after 21 days of inactivity). Any activity exits the sequence naturally.
    After R3, the user is left alone for 90 days before a new cycle can
    start. Tone rule from the spec: never guilt-trip absence.
    """
    from .models import User
    from .email_sequences import (
        REENGAGEMENT_EMAILS, get_last_activity, is_crisis_suppressed,
        marketing_unsubscribe_url, INACTIVITY_DAYS, REENGAGEMENT_REENTRY_DAYS,
        REENGAGEMENT_MAX_SENDS_PER_RUN,
    )

    now = timezone.now()
    inactivity_cutoff = now - timedelta(days=INACTIVITY_DAYS)
    reentry_cutoff = now - timedelta(days=REENGAGEMENT_REENTRY_DAYS)
    site_url = getattr(settings, 'SITE_URL', 'https://myrecoverypal.com')

    users = User.objects.filter(
        is_active=True,
        email_notifications=True,
        marketing_emails_enabled=True,
        date_joined__lt=inactivity_cutoff,  # never during onboarding
    )

    sent_count = 0

    def render_and_send(user, email):
        context = {
            'user': user,
            'site_url': site_url,
            'current_year': now.year,
            'unsubscribe_url': marketing_unsubscribe_url(user),
        }
        html_message = render_to_string(email['template'], context)
        plain_message = strip_tags(html_message)
        success, error = send_email(
            subject=email['subject'],
            plain_message=plain_message,
            html_message=html_message,
            recipient_email=user.email,
        )
        if not success:
            raise Exception(f"send failed: {error}")

    for user in users:
        if sent_count >= REENGAGEMENT_MAX_SENDS_PER_RUN:
            logger.info(
                f"Re-engagement sequence: per-run cap "
                f"({REENGAGEMENT_MAX_SENDS_PER_RUN}) reached, remaining "
                f"users deferred to next run")
            break
        try:
            if get_last_activity(user) > inactivity_cutoff:
                continue  # active -> exit sequence
            if is_crisis_suppressed(user):
                continue

            r1 = user.reengagement_email_1_sent
            r3 = user.reengagement_email_3_sent

            if r3 and r3 > reentry_cutoff:
                continue  # sequence finished recently; leave them alone

            if r1 is None or r1 < reentry_cutoff:
                # Start (or restart) a cycle with R1.
                render_and_send(user, REENGAGEMENT_EMAILS[0])
                user.reengagement_email_1_sent = now
                user.reengagement_email_2_sent = None
                user.reengagement_email_3_sent = None
                user.save(update_fields=[
                    'reengagement_email_1_sent',
                    'reengagement_email_2_sent',
                    'reengagement_email_3_sent',
                ])
            elif user.reengagement_email_2_sent is None and \
                    r1 <= now - timedelta(days=5):
                render_and_send(user, REENGAGEMENT_EMAILS[1])
                user.reengagement_email_2_sent = now
                user.save(update_fields=['reengagement_email_2_sent'])
            elif user.reengagement_email_3_sent is None and \
                    r1 <= now - timedelta(days=12):
                render_and_send(user, REENGAGEMENT_EMAILS[2])
                user.reengagement_email_3_sent = now
                user.save(update_fields=['reengagement_email_3_sent'])
            else:
                continue

            sent_count += 1
            time.sleep(0.5)

        except Exception as e:
            logger.error(f"Error in re-engagement sequence for user {user.pk}: {e}")

    logger.info(f"Re-engagement sequence: sent={sent_count}")
    return {'sent': sent_count}


# ========================================
# Daily Check-in Reminder
# ========================================


# Check-in reminders go out at 5 PM in each member's own time zone. Members
# whose browser hasn't reported a zone get US Central (most members are US).
CHECKIN_REMINDER_LOCAL_HOUR = 17
CHECKIN_REMINDER_FALLBACK_TZ = 'America/Chicago'


@shared_task(bind=True, max_retries=3)
def send_checkin_reminders(self):
    """
    Remind engaged members (they've checked in before) who haven't checked in
    today. Runs hourly and handles each member at CHECKIN_REMINDER_LOCAL_HOUR
    in their own time zone; "today" is their local date. It used to run once
    at 17:00 UTC with the UTC date: 1 PM Eastern, ~4 AM in Australia, and a
    day ahead in Asia, so people who had checked in still got reminded.
    """
    from .models import User

    now = timezone.now()
    last_reminder_cutoff = now - timedelta(hours=20)

    # Users who:
    # - Have email notifications enabled
    # - Have checked in at least once before
    # - Haven't received a reminder in the last 20 hours
    candidates = User.objects.filter(
        email_notifications=True,
        daily_checkins__isnull=False,
    ).exclude(
        last_checkin_reminder_sent__gte=last_reminder_cutoff
    ).distinct()

    sent_count = 0
    failed_count = 0
    site_url = getattr(settings, 'SITE_URL', 'https://myrecoverypal.com')

    from .push_notifications import PushNotificationService

    due = []
    for user in candidates:
        zone = _user_zoneinfo(user, fallback=CHECKIN_REMINDER_FALLBACK_TZ)
        local_now = now.astimezone(zone)
        if local_now.hour != CHECKIN_REMINDER_LOCAL_HOUR:
            continue
        if user.daily_checkins.filter(date=local_now.date()).exists():
            continue
        due.append((user, zone))

    for user, zone in due:
        try:
            # Streak and day count are relative to the member's local today.
            with timezone.override(zone):
                streak = user.get_checkin_streak()
                days_sober = user.get_days_sober()
            last_checkin = user.daily_checkins.order_by('-date').first()

            html_message = render_to_string('emails/checkin_reminder.html', {
                'user': user,
                'site_url': site_url,
                'streak': streak,
                'last_checkin_date': last_checkin.date if last_checkin else None,
                'days_sober': days_sober,
                'current_year': timezone.now().year,
            })
            plain_message = strip_tags(html_message)

            success, error = send_email(
                subject=f"Take your daily pledge and check in, {user.first_name or user.username}",
                plain_message=plain_message,
                html_message=html_message,
                recipient_email=user.email,
            )

            if not success:
                raise Exception(f"Failed to send check-in reminder to user {user.pk}: {error}")

            # In-app notification + push (iOS/Android/web)
            try:
                PushNotificationService.notify_checkin_reminder(user, streak=streak)
            except Exception as push_err:
                logger.warning(f"Check-in push failed for user {user.pk}: {push_err}")

            user.last_checkin_reminder_sent = timezone.now()
            user.save(update_fields=['last_checkin_reminder_sent'])
            sent_count += 1

            # Small delay between emails to avoid rate limiting
            time.sleep(0.5)

        except Exception as e:
            failed_count += 1
            logger.error(f"Error sending check-in reminder to user {user.pk}: {e}")

    logger.info(f"Check-in reminders sent to {sent_count} users, {failed_count} failed")
    return sent_count


COACH_FOLLOWUP_LOCAL_HOUR = 10


def _email_coach_followup(user, link):
    """Tell the member by email that Anchor left a note: most members never
    reopen the app to see the card, and web members get no push. The email
    carries no reason and none of Anchor's words. Never raises. It has its
    own off switch (anchor_followup_emails) so a member can stop these
    without losing reminders and push."""
    if not (user.email_notifications and user.anchor_followup_emails and user.email):
        return
    try:
        site_url = getattr(settings, 'SITE_URL', 'https://www.myrecoverypal.com')
        html_message = render_to_string('emails/anchor_followup.html', {
            'note_url': f'{site_url}{link}',
            'site_url': site_url,
        })
        ok, error = send_email(
            subject='A note from Anchor',
            plain_message=(f'Anchor left you a note on MyRecoveryPal.\n\nRead it: {site_url}{link}\n\n'
                           f'To stop these, untick "Email me when Anchor leaves a note" in Settings, '
                           f'under Email Preferences: {site_url}/accounts/edit-profile/'),
            html_message=html_message,
            recipient_email=user.email,
        )
        if not ok:
            logger.error(f"Anchor follow-up email not sent for user {user.id}: {error}")
    except Exception as e:
        logger.error(f"Anchor follow-up email failed for user {user.id}: {e}")


@shared_task
def send_coach_followups():
    """
    The morning after a hard check-in (DailyCheckIn.needs_support), Anchor
    reaches out first: a 'followup' coach session with a personal message,
    plus an in-app notification and push. Runs hourly and handles each member
    at COACH_FOLLOWUP_LOCAL_HOUR in their own time zone. Free for everyone and
    exempt from the coach's message limit: it follows a struggling day, and a
    member is never paywalled mid-struggle. Push text stays generic so nothing
    personal shows on a lock screen.
    """
    from django.db.models import Q
    from .coach_service import generate_followup_message
    from .models import CoachMessage, DailyCheckIn, Notification, RecoveryCoachSession
    from .push_notifications import PushNotificationService

    now = timezone.now()
    hard_checkins = DailyCheckIn.objects.filter(
        Q(mood__lte=2) | Q(craving_level__gte=3),
        date__gte=(now - timedelta(days=2)).date(),
        user__is_active=True,
    ).exclude(
        coach_sessions__trigger='followup',
    ).select_related('user')

    sent = 0
    for checkin in hard_checkins:
        user = checkin.user
        zone = _user_zoneinfo(user, fallback=CHECKIN_REMINDER_FALLBACK_TZ)
        local_now = now.astimezone(zone)
        if local_now.hour != COACH_FOLLOWUP_LOCAL_HOUR:
            continue
        if checkin.date != local_now.date() - timedelta(days=1):
            continue
        try:
            today_checkin = user.daily_checkins.filter(date=local_now.date()).first()
            with timezone.override(zone):
                text = generate_followup_message(user, checkin, today_checkin)
            session = RecoveryCoachSession.objects.create(
                user=user, trigger='followup', triggering_checkin=checkin,
                is_active=False, title='Anchor checked in',
            )
            CoachMessage.objects.create(session=session, role='assistant', content=text)
            link = f'/accounts/recovery-coach/session/{session.id}/'
            Notification.objects.create(
                recipient=user, sender=None, notification_type='coach_followup',
                title='Anchor checked in on you', message='How are you doing today?',
                link=link,
            )
            try:
                PushNotificationService._send_push(
                    recipient=user, notification_type='coach_followup',
                    data={'type': 'coach_followup', 'link': link},
                )
            except Exception as e:  # the email below must not depend on the push
                logger.error(f"Anchor follow-up push failed for user {user.id}: {e}")
            _email_coach_followup(user, link)
            sent += 1
        except Exception as e:
            logger.error(f"Anchor follow-up failed for user {user.id}: {e}")

    logger.info(f"Anchor follow-ups sent: {sent}")
    return sent


# ========================================
# Weekly Digest Email
# ========================================

MILESTONE_DAYS = [1, 7, 14, 30, 60, 90, 180, 365, 548, 730, 1095, 1460, 1825, 2555, 3650]


def _build_premium_recap(user, today):
    """Personal week-in-review stats for premium subscribers' weekly digest.
    Returns a dict, or None for free users / users with nothing to show."""
    from django.db.models import Avg
    from .models import DailyCheckIn

    try:
        if not user.subscription.is_premium():
            return None
    except Exception:
        return None

    week_ago = today - timedelta(days=7)
    two_weeks_ago = today - timedelta(days=14)

    this_week = DailyCheckIn.objects.filter(user=user, date__gt=week_ago, date__lte=today)
    last_week = DailyCheckIn.objects.filter(user=user, date__gt=two_weeks_ago, date__lte=week_ago)

    checkin_count = this_week.count()
    stats = this_week.aggregate(mood=Avg('mood'), craving=Avg('craving_level'))
    prev_stats = last_week.aggregate(mood=Avg('mood'), craving=Avg('craving_level'))

    days_sober = user.get_days_sober() or 0
    next_milestone = next((m for m in MILESTONE_DAYS if m > days_sober), None)

    try:
        pledge_streak = user.get_pledge_streak()
    except Exception:
        pledge_streak = 0
    try:
        checkin_streak = user.get_checkin_streak()
    except Exception:
        checkin_streak = 0

    if checkin_count == 0 and days_sober == 0 and pledge_streak == 0:
        return None

    def _trend(current, previous, lower_is_better=False):
        if current is None or previous is None:
            return ''
        delta = current - previous
        if abs(delta) < 0.25:
            return 'steady'
        improving = delta < 0 if lower_is_better else delta > 0
        return 'improving' if improving else 'dipping'

    return {
        'checkin_count': checkin_count,
        'avg_mood': round(stats['mood'], 1) if stats['mood'] is not None else None,
        'mood_trend': _trend(stats['mood'], prev_stats['mood']),
        'avg_craving': round(stats['craving'], 1) if stats['craving'] is not None else None,
        'craving_trend': _trend(stats['craving'], prev_stats['craving'], lower_is_better=True),
        'pledge_streak': pledge_streak,
        'checkin_streak': checkin_streak,
        'days_sober': days_sober,
        'next_milestone': next_milestone,
        'days_to_milestone': (next_milestone - days_sober) if next_milestone else None,
    }


# Members with a quiet week still get the digest (for its library section)
# if they've logged in this recently.
LIBRARY_DIGEST_ACTIVE_DAYS = 90


@shared_task(bind=True, max_retries=3)
def send_weekly_digests(self):
    """
    Send weekly digest emails summarizing activity.
    Includes: new followers, missed posts, community highlights — and for
    premium subscribers, a personal week-in-review recap.
    """
    from .models import User, SocialPost, UserConnection, Notification
    from django.db import models as db_models

    one_week_ago = timezone.now() - timedelta(days=7)
    last_digest_cutoff = timezone.now() - timedelta(days=6)

    # Users who haven't received a digest in the last 6 days
    users = User.objects.filter(
        email_notifications=True,
        is_active=True,
    ).exclude(
        last_weekly_digest_sent__gte=last_digest_cutoff
    )

    sent_count = 0
    failed_count = 0
    skipped_count = 0
    site_url = getattr(settings, 'SITE_URL', 'https://myrecoverypal.com')

    for user in users:
        try:
            # Gather digest content
            new_followers = UserConnection.objects.filter(
                following=user,
                connection_type='follow',
                created_at__gte=one_week_ago
            ).select_related('follower')[:5]

            # Unread notifications count
            unread_notifications = Notification.objects.filter(
                recipient=user,
                is_read=False,
                created_at__gte=one_week_ago
            ).count()

            # Popular posts from people they follow
            following_ids = UserConnection.objects.filter(
                follower=user,
                connection_type='follow'
            ).values_list('following_id', flat=True)
            popular_posts = SocialPost.objects.live().filter(
                author_id__in=following_ids,
                live_at__gte=one_week_ago,
                visibility='public'
            ).select_related('author').annotate(
                like_count=db_models.Count('likes')
            ).order_by('-like_count')[:3]

            # Premium subscribers get a personal week-in-review recap
            premium_recap = _build_premium_recap(user, timezone.now().date())

            # The library section (this week's reflection, a guided session,
            # their open program lesson) is always there, so members with a
            # quiet week still hear from us, but only if they've logged in
            # within LIBRARY_DIGEST_ACTIVE_DAYS. Weekly mail to long-dormant
            # accounts would hurt deliverability.
            from resources.digest import library_block
            library = library_block(user, site_url)
            quiet = (not new_followers.exists() and unread_notifications == 0
                     and not popular_posts.exists() and premium_recap is None)
            recently_active = bool(user.last_login and
                                   user.last_login >= timezone.now() - timedelta(days=LIBRARY_DIGEST_ACTIVE_DAYS))
            if quiet and not recently_active:
                skipped_count += 1
                continue

            html_message = render_to_string('emails/weekly_digest.html', {
                'user': user,
                'site_url': site_url,
                'new_followers': new_followers,
                'new_follower_count': new_followers.count(),
                'unread_notifications': unread_notifications,
                'popular_posts': popular_posts,
                'days_sober': user.get_days_sober(),
                'premium_recap': premium_recap,
                'library': library,
                'current_year': timezone.now().year,
            })
            plain_message = strip_tags(html_message)

            success, error = send_email(
                subject="Your weekly recovery recap 📬",
                plain_message=plain_message,
                html_message=html_message,
                recipient_email=user.email,
            )

            if not success:
                raise Exception(f"Failed to send weekly digest to user {user.pk}: {error}")

            user.last_weekly_digest_sent = timezone.now()
            user.save(update_fields=['last_weekly_digest_sent'])
            sent_count += 1

            # Small delay between emails to avoid rate limiting
            time.sleep(0.5)

        except Exception as e:
            failed_count += 1
            logger.error(f"Error sending weekly digest to user {user.pk}: {e}")

    logger.info(f"Weekly digests sent to {sent_count} users, {failed_count} failed, {skipped_count} skipped (no activity)")
    return sent_count


# ========================================
# Meeting Reminders
# ========================================

@shared_task(
    bind=True,
    autoretry_for=(OperationalError,),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=5,
)
def send_meeting_reminders(self):
    """
    Send reminders for bookmarked meetings starting in ~30 minutes.
    Runs every 15 minutes to catch meetings in the 20-40 minute window.
    """
    from apps.support_services.models import UserBookmark
    from .push_notifications import PushNotificationService
    import pytz

    now = timezone.now()
    sent_count = 0
    failed_count = 0
    site_url = getattr(settings, 'SITE_URL', 'https://myrecoverypal.com')

    # Get all meeting bookmarks where:
    # - User has reminder enabled
    # - Meeting exists (is bookmarked)
    # - Hasn't been reminded in the last 20 hours
    last_reminder_cutoff = now - timedelta(hours=20)

    bookmarks = UserBookmark.objects.filter(
        meeting__isnull=False,
        reminder_enabled=True,
        user__email_notifications=True,
    ).exclude(
        last_reminder_sent__gte=last_reminder_cutoff
    ).select_related('user', 'meeting')

    for bookmark in bookmarks:
        try:
            meeting = bookmark.meeting
            user = bookmark.user

            # Skip if meeting has no time set
            if not meeting.time:
                continue

            # Get the meeting timezone
            try:
                meeting_tz = pytz.timezone(meeting.timezone or 'America/Chicago')
            except pytz.exceptions.UnknownTimeZoneError:
                meeting_tz = pytz.timezone('America/Chicago')

            # Get current time in meeting's timezone
            now_in_meeting_tz = now.astimezone(meeting_tz)
            today_weekday = (now_in_meeting_tz.weekday() + 1) % 7  # Convert to Sunday=0

            # Check if meeting is today
            if meeting.day != today_weekday:
                continue

            # Create datetime for today's meeting
            from datetime import datetime
            meeting_datetime = meeting_tz.localize(
                datetime.combine(now_in_meeting_tz.date(), meeting.time)
            )

            # Calculate minutes until meeting
            time_until_meeting = meeting_datetime - now_in_meeting_tz
            minutes_until = time_until_meeting.total_seconds() / 60

            # Send reminder if meeting is 20-40 minutes away
            if 20 <= minutes_until <= 40:
                # Send push notification
                PushNotificationService.notify_meeting_reminder(user, meeting)

                # Send email reminder
                meeting_name = meeting.name or meeting.group or 'Your meeting'
                html_message = render_to_string('emails/meeting_reminder.html', {
                    'user': user,
                    'meeting': meeting,
                    'meeting_name': meeting_name,
                    'meeting_time': meeting.time.strftime('%I:%M %p'),
                    'site_url': site_url,
                    'current_year': now.year,
                })
                plain_message = strip_tags(html_message)

                success, error = send_email(
                    subject=f"Meeting Reminder: {meeting_name} starts soon!",
                    plain_message=plain_message,
                    html_message=html_message,
                    recipient_email=user.email,
                )

                if not success:
                    logger.warning(f"Failed to send meeting reminder email to user {user.pk}: {error}")

                # Update last reminder sent
                bookmark.last_reminder_sent = now
                bookmark.save(update_fields=['last_reminder_sent'])
                sent_count += 1

                logger.info(f"Meeting reminder sent to user {user.pk} for {meeting_name}")

                # Small delay between emails
                time.sleep(0.5)

        except Exception as e:
            failed_count += 1
            logger.error(f"Error sending meeting reminder for bookmark {bookmark.id}: {e}")

    logger.info(f"Meeting reminders sent: {sent_count}, failed: {failed_count}")
    return sent_count


# ========================================
# Recovery Pal Accountability Nudges
# ========================================

@shared_task(bind=True, max_retries=3)
def send_pal_accountability_nudges(self):
    """
    Send accountability nudges for Recovery Pals when one hasn't checked in for 3+ days.

    Both users receive notifications:
    - Inactive user: Reminder to check in (their pal is thinking of them)
    - Active pal: Prompt to reach out and support

    Runs daily at 2 PM UTC. Max one nudge per relationship every 3 days.
    """
    from .models import User, RecoveryPal, DailyCheckIn
    from .push_notifications import PushNotificationService

    now = timezone.now()
    three_days_ago = now - timedelta(days=3)
    nudge_cooldown = now - timedelta(days=3)  # Don't re-nudge within 3 days

    sent_count = 0
    failed_count = 0
    skipped_count = 0
    site_url = getattr(settings, 'SITE_URL', 'https://myrecoverypal.com')

    # Get all active pal relationships
    active_pals = RecoveryPal.objects.filter(status='active').select_related('user1', 'user2')

    for pal_rel in active_pals:
        try:
            user1, user2 = pal_rel.user1, pal_rel.user2

            # Get last check-in for each user
            user1_last_checkin = DailyCheckIn.objects.filter(user=user1).order_by('-date').first()
            user2_last_checkin = DailyCheckIn.objects.filter(user=user2).order_by('-date').first()

            # Determine who is inactive (no check-in in 3+ days)
            user1_inactive = not user1_last_checkin or user1_last_checkin.date < three_days_ago.date()
            user2_inactive = not user2_last_checkin or user2_last_checkin.date < three_days_ago.date()

            # Skip if both active or both inactive (no clear active/inactive pair)
            if user1_inactive == user2_inactive:
                skipped_count += 1
                continue

            # Identify inactive and active users
            inactive_user = user1 if user1_inactive else user2
            active_user = user2 if user1_inactive else user1
            inactive_last_checkin = user1_last_checkin if user1_inactive else user2_last_checkin

            # Calculate days since last check-in
            if inactive_last_checkin:
                days_inactive = (now.date() - inactive_last_checkin.date).days
            else:
                days_inactive = 7  # Default if never checked in

            # Check throttling (once per 3 days per inactive user)
            if inactive_user.last_pal_nudge_sent and inactive_user.last_pal_nudge_sent > nudge_cooldown:
                skipped_count += 1
                continue

            # Skip users with notifications disabled
            if not inactive_user.email_notifications or not active_user.email_notifications:
                skipped_count += 1
                continue

            # Send nudge to inactive user
            active_pal_name = active_user.first_name or active_user.username

            # Send in-app notification to inactive user
            PushNotificationService.notify_pal_nudge_inactive(
                inactive_user=inactive_user,
                active_pal=active_user,
                days_inactive=days_inactive
            )

            # Send email to inactive user
            html_message = render_to_string('emails/pal_nudge_inactive.html', {
                'user': inactive_user,
                'pal': active_user,
                'pal_name': active_pal_name,
                'days_inactive': days_inactive,
                'shared_goals': pal_rel.shared_goals,
                'site_url': site_url,
                'current_year': now.year,
            })
            plain_message = strip_tags(html_message)

            success, error = send_email(
                subject=f"{active_pal_name} is thinking of you",
                plain_message=plain_message,
                html_message=html_message,
                recipient_email=inactive_user.email,
            )

            if not success:
                logger.warning(f"Failed to send pal nudge email to inactive user user {inactive_user.pk}: {error}")

            # Send nudge to active pal
            inactive_pal_name = inactive_user.first_name or inactive_user.username

            # Send in-app notification to active pal
            PushNotificationService.notify_pal_nudge_active(
                active_pal=active_user,
                inactive_user=inactive_user,
                days_inactive=days_inactive
            )

            # Send email to active pal
            html_message = render_to_string('emails/pal_nudge_active.html', {
                'user': active_user,
                'pal': inactive_user,
                'pal_name': inactive_pal_name,
                'days_inactive': days_inactive,
                'shared_goals': pal_rel.shared_goals,
                'site_url': site_url,
                'current_year': now.year,
            })
            plain_message = strip_tags(html_message)

            success, error = send_email(
                subject=f"{inactive_pal_name} could use your support",
                plain_message=plain_message,
                html_message=html_message,
                recipient_email=active_user.email,
            )

            if not success:
                logger.warning(f"Failed to send pal nudge email to active user user {active_user.pk}: {error}")

            # Update tracking on inactive user
            inactive_user.last_pal_nudge_sent = now
            inactive_user.save(update_fields=['last_pal_nudge_sent'])
            sent_count += 1

            logger.info(f"Pal accountability nudge sent: user {inactive_user.pk} (inactive) <-> user {active_user.pk} (active)")

            # Small delay between emails to avoid rate limiting
            time.sleep(0.5)

        except Exception as e:
            failed_count += 1
            logger.error(f"Error sending pal nudge for relationship {pal_rel.id}: {e}")

    logger.info(f"Pal accountability nudges: {sent_count} sent, {failed_count} failed, {skipped_count} skipped")
    return sent_count


# ========================================
# Invite Email (existing)
# ========================================

@shared_task(bind=True, max_retries=3)
def send_invite_email_task(self, invite_code_id):
    """
    Celery task to send invite email asynchronously
    """
    from .invite_models import InviteCode
    
    try:
        invite_code = InviteCode.objects.get(id=invite_code_id)
        success = invite_code.send_invite_email()
        
        if success:
            logger.info(f"Successfully sent invite email to invite {invite_code.pk}")
        else:
            logger.warning(f"Failed to send invite email to invite {invite_code.pk}")
            
        return success
    except InviteCode.DoesNotExist:
        logger.error(f"InviteCode {invite_code_id} does not exist")
        return False
    except Exception as e:
        logger.error(f"Error sending invite email: {e}")
        # Retry after 60 seconds
        raise self.retry(exc=e, countdown=60)


# ========================================
# Premium Trial Nudge Email (Day 5)
# ========================================

@shared_task(bind=True, max_retries=3)
def send_premium_trial_nudge(self):
    """
    Send premium trial nudge email to users who:
    - Joined 5+ days ago
    - Have NOT started a Premium trial
    - Have NOT received this nudge yet
    Runs daily at 11:00 AM.
    """
    from .models import User

    five_days_ago = timezone.now() - timedelta(days=5)
    site_url = getattr(settings, 'SITE_URL', 'https://myrecoverypal.com')

    # Users who joined 5+ days ago, haven't been nudged, and aren't premium
    users = User.objects.filter(
        is_active=True,
        email_notifications=True,
        date_joined__lte=five_days_ago,
        premium_nudge_sent__isnull=True,
    )

    sent_count = 0
    failed_count = 0

    for user in users:
        # Skip users who already have an active premium subscription
        try:
            if hasattr(user, 'subscription') and user.subscription.is_premium():
                continue
        except Exception:
            pass

        try:
            days_since_signup = (timezone.now() - user.date_joined).days

            html_message = render_to_string('emails/premium_trial_nudge.html', {
                'user': user,
                'days_since_signup': days_since_signup,
                'site_url': site_url,
                'current_year': timezone.now().year,
            })
            plain_message = strip_tags(html_message)

            success = send_email(
                subject=f"Your AI Recovery Coach is waiting, {user.first_name or user.username}",
                plain_message=plain_message,
                html_message=html_message,
                recipient_email=user.email,
            )

            if success:
                user.premium_nudge_sent = timezone.now()
                user.save(update_fields=['premium_nudge_sent'])
                sent_count += 1
                logger.info(f"Sent premium nudge to user {user.pk}")
            else:
                failed_count += 1
                logger.warning(f"Failed to send premium nudge to user {user.pk}")

        except Exception as e:
            failed_count += 1
            logger.error(f"Error sending premium nudge to user {user.pk}: {e}")

    logger.info(f"Premium trial nudge: sent={sent_count}, failed={failed_count}")
    return {'sent': sent_count, 'failed': failed_count}


def _trial_ending_email(user, sub, site_url):
    """(html, plain) for the day-before trial-ending email: what they used
    during the trial, what Premium keeps, and the founding-member price
    while that offer runs."""
    from django.template.loader import render_to_string
    from django.utils.html import strip_tags
    from . import founding_offer, trial_experiment
    from .payment_models import SubscriptionPlan

    trial_days = trial_experiment.NO_CARD_TRIAL_DAYS if trial_experiment.is_no_card_trial(user) else 14
    usage = trial_experiment.usage_summary(user, sub.trial_end - timedelta(days=trial_days))
    yearly = SubscriptionPlan.objects.filter(tier='premium', billing_period='yearly', is_active=True).first()
    founding = founding_offer.context_for(user, yearly).get('founding_offer')
    html = render_to_string('emails/trial_ending.html', {
        'first_name': user.first_name or user.username,
        'trial_days': trial_days,
        'usage': usage,
        'used_any': any(usage.values()),
        'founding': founding if founding and founding.get('eligible') else None,
        'founding_url': f"{site_url}/accounts/founding/",
        'keep_url': f"{site_url}/accounts/keep-premium/",
    })
    return html, strip_tags(html)


@shared_task(bind=True, max_retries=3)
def send_trial_ending_notifications(self):
    """
    Notify users whose no-card Premium trial ends tomorrow (the trial A/B
    test's no-card variant, or a legacy signup trial).
    Sends email + creates in-app notification.
    Runs daily at 10:00 AM.
    """
    from .models import User, Notification
    from .payment_models import Subscription

    site_url = getattr(settings, 'SITE_URL', 'https://www.myrecoverypal.com')

    # Find subscriptions where trial ends within next 24-48 hours
    now = timezone.now()
    tomorrow_start = now + timedelta(hours=24)
    tomorrow_end = now + timedelta(hours=48)

    from django.db.models import Q

    # Legacy no-card signup trials only. Card trials are Stripe's: those users
    # will be charged, not "lose access", and Stripe's trial_will_end webhook
    # emails them (handle_trial_will_end).
    expiring_subs = Subscription.objects.filter(
        status='trialing',
        trial_end__gte=tomorrow_start,
        trial_end__lt=tomorrow_end,
    ).filter(
        Q(stripe_subscription_id__isnull=True) | Q(stripe_subscription_id='')
    ).select_related('user')

    sent_count = 0
    for sub in expiring_subs:
        user = sub.user

        # Skip if we already notified (check for existing notification)
        if Notification.objects.filter(
            recipient=user,
            notification_type='milestone',
            link='/accounts/keep-premium/',
            message__contains='trial ends tomorrow',
        ).exists():
            continue

        # Create in-app notification — one-click conversion link
        try:
            Notification.objects.create(
                recipient=user,
                sender=user,
                notification_type='milestone',
                title='Trial Ending Soon',
                message='Your Premium trial ends tomorrow. Keep every program, the full audio library and Anchor.',
                link='/accounts/keep-premium/',
            )
        except Exception as e:
            logger.error(f"Error creating trial-ending notification for user {user.pk}: {e}")

        # Send email
        try:
            subject = f"Your Premium trial ends tomorrow, {user.first_name or user.username}"
            html_message, plain_message = _trial_ending_email(user, sub, site_url)
            success = send_email(
                subject=subject,
                plain_message=plain_message,
                html_message=html_message,
                recipient_email=user.email,
            )

            if success:
                sent_count += 1
                logger.info(f"Sent trial-ending notification to user {user.pk}")
        except Exception as e:
            logger.error(f"Error sending trial-ending email to user {user.pk}: {e}")

    logger.info(f"Trial-ending notifications: sent={sent_count}")
    return {'sent': sent_count}

@shared_task(ignore_result=True)
def gifted_premium_daily():
    """Gifted years of Premium: remind a week before the end, expire after it."""
    from . import gifts
    sent = gifts.send_ending_reminders()
    expired = gifts.expire_ended()
    logger.info(f"Gifted Premium: reminders={sent}, expired={expired}")


@shared_task(ignore_result=True)
def resync_apple_subscriptions():
    """Apple subscriptions renew or lapse in the App Store, and only the app
    reported that (ios_subscription_sync), so a member who cancelled and never
    reopened the app kept Premium forever. Once a period has ended, ask
    RevenueCat: renewed -> new end date, lapsed -> Free. An outage changes
    nothing and is retried the next day."""
    from dateutil.parser import parse as parse_date
    from .payment_models import Subscription
    from .payment_views import _fetch_revenuecat_subscriber

    now = timezone.now()
    due = (Subscription.objects
           .filter(subscription_source='apple', status='active', current_period_end__lt=now)
           .exclude(tier='free')
           .exclude(revenuecat_app_user_id__isnull=True)
           .exclude(revenuecat_app_user_id=''))
    renewed = lapsed = 0
    for sub in due:
        subscriber = _fetch_revenuecat_subscriber(sub.revenuecat_app_user_id)
        if subscriber is None:
            continue
        entitlement = (subscriber.get('entitlements') or {}).get('premium')
        expires = (parse_date(entitlement['expires_date'])
                   if entitlement and entitlement.get('expires_date') else None)
        if entitlement and (expires is None or expires > now):
            sub.current_period_end = expires  # None = lifetime; stops re-checking
            sub.save(update_fields=['current_period_end', 'updated_at'])
            renewed += 1
        else:
            sub.tier = 'free'
            sub.status = 'canceled'
            sub.save(update_fields=['tier', 'status', 'updated_at'])
            lapsed += 1
    logger.info(f"Apple subscriptions resynced: renewed={renewed}, lapsed={lapsed}")


@shared_task(bind=True, max_retries=3)
def expire_ended_trials(self):
    """Downgrade trials whose 14-day window has passed to free, and email the user.

    Runs daily. Real payers are status='active' (never matched); the stripe
    guard is belt-and-suspenders against a trialing row that somehow has a
    live Stripe subscription.
    """
    from django.db.models import Q
    from .models import Notification
    from .payment_models import Subscription

    site_url = getattr(settings, 'SITE_URL', 'https://www.myrecoverypal.com')
    now = timezone.now()

    ended = Subscription.objects.filter(
        status='trialing',
        trial_end__lt=now,
    ).filter(
        Q(stripe_subscription_id__isnull=True) | Q(stripe_subscription_id='')
    ).select_related('user')

    downgraded_count = 0
    for sub in ended:
        user = sub.user
        sub.tier = 'free'
        sub.status = 'expired'
        sub.save(update_fields=['tier', 'status'])

        try:
            Notification.objects.create(
                recipient=user,
                sender=user,
                notification_type='milestone',
                title='Your Premium Trial Ended',
                message='Upgrade to keep Anchor, milestone medallions, and analytics.',
                link='/accounts/pricing/',
            )
        except Exception as e:
            logger.error(f"Error creating trial-ended notification for user {user.pk}: {e}")

        try:
            name = user.first_name or user.username
            subject = f"Your Premium trial has ended, {name}"
            plain_message = (
                f"Hi {name},\n\n"
                f"Your Premium trial on MyRecoveryPal has ended, so your "
                f"account is now on the free plan.\n\n"
                f"Upgrade to Premium to get back:\n"
                f"- Every guided program, start to finish\n"
                f"- The full audio library and all 30 daily reflections\n"
                f"- Your saved worksheets and Recovery Workbook\n"
                f"- Anchor, your AI coach (20 messages/day)\n\n"
                f"Upgrade here: {site_url}/accounts/pricing/\n\n"
                f"Your recovery journey matters. We're here for you.\n"
                f"- The MyRecoveryPal Team"
            )
            html_message = f"""
            <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 600px; margin: 0 auto;">
                <div style="background: linear-gradient(135deg, #1e4d8b, #4db8e8); padding: 30px; text-align: center; border-radius: 12px 12px 0 0;">
                    <h1 style="color: white; margin: 0; font-size: 24px;">Your Premium Trial Has Ended</h1>
                </div>
                <div style="padding: 30px; background: white;">
                    <p style="color: #333; font-size: 16px;">Hi {name},</p>
                    <p style="color: #555; font-size: 15px; line-height: 1.6;">Your Premium trial has ended and your account is now on the free plan. Your counter, journal, community and the craving tools stay free. Upgrade any time to get back:</p>
                    <ul style="color: #555; font-size: 15px; line-height: 1.8;">
                        <li><strong>Every guided program</strong>, start to finish</li>
                        <li><strong>The full audio library</strong> and all 30 daily reflections</li>
                        <li><strong>Your saved worksheets</strong> and Recovery Workbook</li>
                        <li><strong>Anchor</strong>, your AI coach: 20 messages/day</li>
                    </ul>
                    <p style="text-align: center; margin: 28px 0;">
                        <a href="{site_url}/accounts/pricing/" style="background: #1e4d8b; color: white; padding: 12px 28px; border-radius: 8px; text-decoration: none; font-weight: 600;">Upgrade to Premium</a>
                    </p>
                </div>
            </div>
            """
            send_email(subject=subject, plain_message=plain_message,
                       html_message=html_message, recipient_email=user.email)
        except Exception as e:
            logger.error(f"Error sending trial-ended email to user {user.pk}: {e}")

        downgraded_count += 1

    logger.info(f"expire_ended_trials: downgraded {downgraded_count} subscriptions")
    return downgraded_count


@shared_task(bind=True, max_retries=3)
def send_winback_offers(self):
    """Email a 50%-off win-back offer to users whose Premium trial lapsed.

    Targets subscriptions that expired 24h–30d ago and haven't been offered yet
    (winback_sent_at is null). The 24h floor gives a beat after the trial-ended
    email; the 30d ceiling avoids blasting long-dormant users on first run.
    Cancelled users are the cheapest revenue pool — a fast 50%-off offer
    recovers 10–15% of them. Runs daily.
    """
    from .payment_models import Subscription

    site_url = getattr(settings, 'SITE_URL', 'https://www.myrecoverypal.com')
    now = timezone.now()

    targets = Subscription.objects.filter(
        status='expired',
        winback_sent_at__isnull=True,
        trial_end__lt=now - timedelta(hours=24),
        trial_end__gte=now - timedelta(days=30),
    ).select_related('user')

    sent_count = 0
    for sub in targets:
        user = sub.user
        if not getattr(user, 'email', None) or not getattr(user, 'email_notifications', True):
            continue
        try:
            name = user.first_name or user.username
            subject = f"Welcome back to Premium — 50% off, {name}"
            link = f"{site_url}/accounts/winback/"
            plain_message = (
                f"Hi {name},\n\n"
                f"We'd love to have you back on Premium. Here's 50% off your "
                f"first 3 months:\n"
                f"- AI Recovery Coach Anchor (20 messages/day)\n"
                f"- Unlimited recovery groups\n"
                f"- 90-day progress analytics\n"
                f"- Journal export\n\n"
                f"Claim your 50% off: {link}\n\n"
                f"Your recovery journey matters. We're here for you.\n"
                f"- The MyRecoveryPal Team"
            )
            html_message = f"""
            <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 600px; margin: 0 auto;">
                <div style="background: linear-gradient(135deg, #2d6a4f, #52b788); padding: 30px; text-align: center; border-radius: 12px 12px 0 0;">
                    <h1 style="color: white; margin: 0; font-size: 24px;">Welcome Back — 50% Off</h1>
                </div>
                <div style="padding: 30px; background: white;">
                    <p style="color: #333; font-size: 16px;">Hi {name},</p>
                    <p style="color: #555; font-size: 15px; line-height: 1.6;">We'd love to have you back. Here's <strong>50% off your first 3 months</strong> of Premium:</p>
                    <ul style="color: #555; font-size: 15px; line-height: 1.8;">
                        <li><strong>AI Recovery Coach Anchor</strong> — 20 messages/day</li>
                        <li><strong>Unlimited recovery groups</strong></li>
                        <li><strong>90-day progress analytics</strong></li>
                        <li><strong>Journal export</strong></li>
                    </ul>
                    <p style="text-align: center; margin: 28px 0;">
                        <a href="{link}" style="background: #2d6a4f; color: white; padding: 14px 32px; border-radius: 50px; text-decoration: none; font-weight: 700;">Claim 50% Off</a>
                    </p>
                    <p style="color: #888; font-size: 13px; text-align: center;">Cancel anytime. No questions asked.</p>
                </div>
            </div>
            """
            success = send_email(subject=subject, plain_message=plain_message,
                                 html_message=html_message, recipient_email=user.email)
            if success:
                sub.winback_sent_at = now
                sub.save(update_fields=['winback_sent_at'])
                sent_count += 1
                logger.info(f"Sent win-back offer to user {user.pk}")
        except Exception as e:
            logger.error(f"Error sending win-back offer to user {user.pk}: {e}")

    logger.info(f"send_winback_offers: sent={sent_count}")
    return {'sent': sent_count}


@shared_task(bind=True, max_retries=3)
def publish_daily_thought(self):
    """
    Ensure today has a DailyRecoveryThought.
    If no pre-seeded quote exists for today, recycle one from 30+ days ago.
    Runs daily at 6:00 AM UTC.
    """
    from .models import DailyRecoveryThought

    today = timezone.now().date()

    if DailyRecoveryThought.objects.filter(date=today).exists():
        logger.info(f"Daily thought already exists for {today}")
        return {'status': 'already_exists'}

    thirty_days_ago = today - timedelta(days=30)
    old_quote = DailyRecoveryThought.objects.filter(
        date__lte=thirty_days_ago
    ).order_by('?').first()

    if old_quote:
        DailyRecoveryThought.objects.create(
            quote=old_quote.quote,
            author_attribution=old_quote.author_attribution,
            reflection_prompt=old_quote.reflection_prompt,
            date=today,
        )
        logger.info(f"Recycled daily thought for {today}")
        return {'status': 'recycled'}

    logger.warning(f"No quotes available to recycle for {today}")


# ========================================
# Supporter Inactivity Alerts
# ========================================

@shared_task(bind=True, max_retries=3)
def send_supporter_inactivity_alerts(self):
    """Notify Close supporters when their member hasn't checked in for N days.

    Behavioral (inactivity-only) — never triggered by check-in content.
    Idempotent per gap via last_inactivity_alert_sent (cooldown = threshold days).
    Returns the number of alerts sent. Runs daily at 6 PM UTC.
    """
    from .models import DailyCheckIn, Notification  # noqa
    from .supporter_models import SupporterLink
    from .views import create_notification

    now = timezone.now()
    today = now.date()
    sent = 0

    links = SupporterLink.objects.filter(
        status='active', preset='close'
    ).select_related('member', 'supporter')
    for link in links:
        if not link.supporter:
            continue
        last = DailyCheckIn.objects.filter(user=link.member).order_by('-date').first()
        days_since = (today - last.date).days if last else link.inactivity_threshold_days + 1
        if days_since < link.inactivity_threshold_days:
            continue
        # Cooldown: don't re-alert within the threshold window.
        if link.last_inactivity_alert_sent and (now - link.last_inactivity_alert_sent).days < link.inactivity_threshold_days:
            continue

        name = link.member.get_full_name() or link.member.username
        create_notification(
            recipient=link.supporter, sender=link.member,
            notification_type='member_inactive', title='Check-in alert',
            message=f"{name} hasn't checked in for {days_since} days.",
        )
        try:
            send_email(
                subject=f"{name} hasn't checked in recently",
                plain_message=(f"{name} hasn't logged a check-in for {days_since} days. "
                               f"A kind message can help. If you're worried about their safety, "
                               f"call or text 988."),
                html_message=(f"<p>{escape(name)} hasn't logged a check-in for {days_since} days. "
                              f"A kind message can help.</p><p>If you're worried about their "
                              f"safety, call or text <strong>988</strong>.</p>"),
                recipient_email=link.supporter.email,
            )
        except Exception as exc:
            logger.warning(f"Supporter inactivity email failed: {exc}")

        link.last_inactivity_alert_sent = now
        link.save(update_fields=['last_inactivity_alert_sent', 'updated_at'])
        sent += 1

    logger.info(f"Supporter inactivity alerts: {sent} sent")
    return sent


# ========================================
# Facility At-Risk Digest (B2B Aftercare)
# ========================================

@shared_task
def send_facility_risk_digest():
    """Weekly: email facility staff the members newly at-risk since last digest."""
    from apps.accounts.facility_models import Facility, FacilityStaff
    from apps.accounts import facility_service as fs

    emails_sent = 0
    for facility in Facility.objects.filter(status='active'):
        newly_at_risk = []
        for m in fs.visible_memberships(facility):
            level = fs.compute_member_risk(m)['risk_level']
            if level == fs.RISK_AT_RISK:
                if m.risk_notified_at is None:
                    newly_at_risk.append(m)
                    m.risk_notified_at = timezone.now()
                    m.save(update_fields=['risk_notified_at'])
            else:
                if m.risk_notified_at is not None:
                    m.risk_notified_at = None
                    m.save(update_fields=['risk_notified_at'])

        if not newly_at_risk:
            continue

        names = [m.user.username for m in newly_at_risk]
        html = render_to_string('emails/facility_risk_digest.html', {
            'facility': facility, 'members': newly_at_risk,
        })
        plain = (f'{len(names)} alumni need attention at {facility.name}: '
                 + ', '.join(names))
        for staff in FacilityStaff.objects.filter(facility=facility).select_related('user'):
            if not staff.user.email:
                continue
            send_email(
                subject=f'{len(names)} alumni need attention — {facility.name}',
                plain_message=plain, html_message=html,
                recipient_email=staff.user.email)
            emails_sent += 1
    return emails_sent


# ========================================
# Court Compliance engagement (Phase 3 retention)
# ========================================

@shared_task
def send_counter_milestone_emails():
    """Hourly: milestone-day emails for calculator visitors who left an email
    but have no account, from 9 AM their time (apps/accounts/counter_emails.py)."""
    from .counter_emails import send_due
    sent = send_due()
    if sent:
        logger.info('Counter milestone emails sent: %d', sent)
    return sent


@shared_task
def send_dry_january_emails():
    """Hourly: the Dec 31 "starts tomorrow" and Jan 15 "halfway" emails, each
    at 9 AM in the member's own time zone (apps/accounts/dry_january.py)."""
    from .dry_january import send_emails
    sent = send_emails()
    if sent:
        logger.info('Dry January emails sent: %d', sent)
    return sent


def _user_zoneinfo(user, fallback='UTC'):
    """ZoneInfo for the user's stored IANA timezone, else `fallback`."""
    from zoneinfo import ZoneInfo
    try:
        return ZoneInfo(user.timezone) if getattr(user, 'timezone', '') else ZoneInfo(fallback)
    except Exception:
        return ZoneInfo(fallback)


# Free members stop getting court reminders this long after their last logged meeting.
FREE_REMINDER_ACTIVE_DAYS = 14


@shared_task
def send_court_meeting_reminders():
    """
    Evening nudge for members who are behind their weekly meeting
    requirement and haven't logged a meeting today (user-local day).
    In-app notification + push, max once per user-local day.

    Court subscribers are always eligible. Free members are eligible once
    they have set a court profile (so the weekly number is theirs, not a
    guess) and only while they are still logging: a meeting in the last
    FREE_REMINDER_ACTIVE_DAYS days. That stops the nudge on its own when a
    court order ends and nobody tells us.
    """
    from .court_models import CourtReportProfile, MeetingAttendance
    from .models import Notification

    sent = 0
    profiles = CourtReportProfile.objects.filter(
        required_meetings_per_week__gt=0,
    ).select_related('user', 'user__subscription')
    active_since = timezone.now() - timedelta(days=FREE_REMINDER_ACTIVE_DAYS)

    for profile in profiles:
        user = profile.user
        sub = getattr(user, 'subscription', None)
        if not (sub and sub.tier == 'court' and sub.is_active()):
            if not MeetingAttendance.objects.filter(
                    user=user, meeting_date__gte=active_since).exists():
                continue

        with timezone.override(_user_zoneinfo(user)):
            today = timezone.localdate()
            # Respect the compliance window if one is set
            if profile.report_period_end and today > profile.report_period_end:
                continue
            if profile.last_meeting_reminder_sent == today:
                continue
            if MeetingAttendance.objects.filter(
                    user=user, meeting_date__date=today).exists():
                continue

            week_start = today - timedelta(days=today.weekday())  # Monday
            week_count = MeetingAttendance.objects.filter(
                user=user,
                meeting_date__date__gte=week_start,
                meeting_date__date__lte=today,
            ).count()
            if week_count >= profile.required_meetings_per_week:
                continue

            remaining = profile.required_meetings_per_week - week_count
            days_left = 7 - today.weekday()  # today counts
            message = (
                f"You're at {week_count} of {profile.required_meetings_per_week} "
                f"meetings this week with {days_left} day{'s' if days_left != 1 else ''} "
                f"left. Attended one today? Logging it takes 20 seconds."
            )

        try:
            Notification.objects.create(
                recipient=user,
                sender=user,
                notification_type='meeting_reminder',
                title=f'{remaining} more meeting{"s" if remaining != 1 else ""} needed this week',
                message=message,
                link='/accounts/court/attendance/',
            )
            try:
                from .push_notifications import PushNotificationService
                PushNotificationService._send_push(
                    recipient=user,
                    notification_type='meeting_reminder',
                    sender=user,
                    data={'link': '/accounts/court/attendance/',
                          'type': 'meeting_reminder'},
                )
            except Exception as push_err:
                logger.warning(f'Court reminder push failed for user {user.pk}: {push_err}')

            profile.last_meeting_reminder_sent = today
            profile.save(update_fields=['last_meeting_reminder_sent'])
            sent += 1
        except Exception as e:
            logger.error(f'Court meeting reminder failed for user {user.pk}: {e}')

    logger.info(f'Court meeting reminders sent: {sent}')
    return sent


@shared_task
def send_court_monthly_po_reports():
    """
    On the 1st of each month: for court users who opted in
    (auto_email_monthly + PO email on file), generate last month's attendance
    report and email it to their probation officer. Notifies the user either
    way — silence about a compliance document is never acceptable.
    """
    from datetime import date
    from .court_models import CourtReportProfile, MeetingAttendance
    from .court_service import email_report_to_po, generate_court_report
    from .models import Notification

    today = timezone.now().date()
    period_end = today.replace(day=1) - timedelta(days=1)   # last day of prev month
    period_start = period_end.replace(day=1)                # first day of prev month

    sent = 0
    profiles = CourtReportProfile.objects.filter(
        auto_email_monthly=True,
        user__subscription__tier='court',
    ).exclude(probation_officer_email='').select_related('user')

    for profile in profiles:
        user = profile.user
        sub = getattr(user, 'subscription', None)
        if not (sub and sub.is_active()):
            continue
        # Once per calendar month, even if the task reruns
        if (profile.last_auto_po_email_sent
                and profile.last_auto_po_email_sent >= today.replace(day=1)):
            continue

        # Never auto-send an empty report: a 0-meeting PDF in a PO's inbox
        # reads as non-compliance. Tell the member instead, so they can log
        # meetings they attended and send it themselves.
        if not MeetingAttendance.objects.filter(
                user=user,
                meeting_date__date__gte=period_start,
                meeting_date__date__lte=period_end).exists():
            profile.last_auto_po_email_sent = today
            profile.save(update_fields=['last_auto_po_email_sent'])
            reports_url = settings.SITE_URL.rstrip('/') + '/accounts/court/reports/'
            message = (
                f'You have no meetings logged for {period_start:%B}, so we did not '
                f'send an empty report to your probation officer. If you attended '
                f'meetings, log them and send the report from your reports page.'
            )
            try:
                send_email(
                    subject=f'Your {period_start:%B} court report was not sent',
                    plain_message=f'{message}\n\n{reports_url}',
                    html_message=f'<p>{message}</p><p><a href="{reports_url}">Open your reports</a></p>',
                    recipient_email=user.email,
                )
            except Exception as e:
                logger.error(f'Empty-month court notice email failed for user {user.pk}: {e}')
            try:
                Notification.objects.create(
                    recipient=user, sender=user,
                    notification_type='meeting_reminder',
                    title=f'{period_start:%B} report not sent: no meetings logged',
                    message=message, link='/accounts/court/reports/',
                )
            except Exception as e:
                logger.error(f'Empty-month court notification failed for user {user.pk}: {e}')
            continue

        try:
            report = generate_court_report(user, period_start, period_end)
            success, err = email_report_to_po(report, profile.probation_officer_email)
        except Exception as e:
            logger.error(f'Auto PO report failed for user {user.pk}: {e}')
            success, err = False, str(e)

        if success:
            profile.last_auto_po_email_sent = today
            profile.save(update_fields=['last_auto_po_email_sent'])
            title = f'Report sent to {profile.probation_officer_name or "your probation officer"}'
            message = (
                f'Your {period_start:%B} attendance report ({report.attendance_count} '
                f'meetings) was emailed to {profile.probation_officer_email} with its '
                f'verification link.'
            )
            link = '/accounts/court/reports/'
            sent += 1
        else:
            title = 'Monthly report could not be sent'
            message = (
                f'We could not email your {period_start:%B} report to your probation '
                f'officer ({err}). Please send it manually from your reports page.'
            )
            link = '/accounts/court/reports/'

        try:
            Notification.objects.create(
                recipient=user, sender=user,
                notification_type='meeting_reminder',
                title=title, message=message, link=link,
            )
        except Exception as e:
            logger.error(f'Auto PO report notification failed for user {user.pk}: {e}')

    logger.info(f'Court monthly PO reports sent: {sent}')
    return sent


# Keepsake fulfilment tasks live with their service code; import them here so
# Celery's autodiscover_tasks() (which only imports tasks.py) registers them.
from apps.accounts.keepsakes import (  # noqa: E402, F401
    send_keepsake_to_production, submit_keepsake_order, sweep_stranded_keepsakes,
)
from apps.accounts.medallion_pack import prerender_pack_video  # noqa: E402, F401
