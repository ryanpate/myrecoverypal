"""
Admin site dashboard for MyRecoveryPal (staff only).

Members, activity, what each feature is used for, Anchor, plans and money,
and reach. "Members" are active, non-staff accounts, as in
`manage.py engagement_report`, which has the deeper retention and funnel
breakdowns.

Access at: /admin/dashboard/
A/B Testing results at: /admin/dashboard/ab-tests/
"""

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal

from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.shortcuts import render
from django.utils import timezone

from .ab_testing import ABTest, ABTestingService
from .court_models import CourtReportPurchase, MeetingAttendance
from .event_models import FeatureEvent
from .gift_models import PremiumGift
from .models import (
    CoachMessage, CounterEmail, DailyCheckIn, DailyPledge, DeviceToken,
    PostReaction, RecoveryCoachSession, SavedBadge, SocialPost,
    SocialPostComment, SupportMessage, User, UserConnection,
)
from .payment_models import Subscription, Transaction
from .plan_models import RelapsePreventionPlan


def _feature_sources():
    """(label, queryset, user field, date field) for every dated row a member writes,
    then the recorded views (FeatureEvent) that leave no row of their own."""
    from apps.journal.models import JournalEntry
    from apps.support_services.models import UserBookmark
    from resources.models import (
        AudioReminder, ProgramDayCompletion, ProgramEnrollment,
        ReflectionFavorite, WorksheetEntry,
    )
    written = [
        ('Daily check-ins', DailyCheckIn.objects, 'user_id', 'date'),
        ('Daily pledges', DailyPledge.objects, 'user_id', 'date'),
        ('Anchor messages', CoachMessage.objects.filter(role='user'),
         'session__user_id', 'created_at'),
        ('Feed posts', SocialPost.objects.live(), 'author_id', 'created_at'),
        ('Comments', SocialPostComment.objects, 'author_id', 'created_at'),
        ('Reactions', PostReaction.objects, 'user_id', 'created_at'),
        ('Follows', UserConnection.objects.exclude(connection_type='block'),
         'follower_id', 'created_at'),
        ('Direct messages', SupportMessage.objects, 'sender_id', 'created_at'),
        ('Journal entries', JournalEntry.objects, 'user_id', 'created_at'),
        ('Program enrolments', ProgramEnrollment.objects, 'user_id', 'started_at'),
        ('Program lessons done', ProgramDayCompletion.objects,
         'enrollment__user_id', 'completed_on'),
        ('Worksheets saved', WorksheetEntry.objects, 'user_id', 'created_at'),
        ('Reflections saved', ReflectionFavorite.objects, 'user_id', 'created_at'),
        ('Audio reminders set', AudioReminder.objects, 'user_id', 'created_at'),
        ('Meetings saved', UserBookmark.objects, 'user_id', 'created_at'),
        ('Court attendance logged', MeetingAttendance.objects, 'user_id', 'created_at'),
        ('Relapse prevention plans', RelapsePreventionPlan.objects, 'user_id', 'created_at'),
        ('Medallions saved', SavedBadge.objects, 'user_id', 'created_at'),
    ]
    viewed = [
        ('Today page visits', 'visit'),
        ('Guided audio plays', 'audio_play'),
        ('Daily reflection views', 'reflection_view'),
        ('Program lesson views', 'program_day_view'),
        ('Library visits', 'library_view'),
        ('Craving SOS opens', 'sos_view'),
        ('Workbook downloads', 'workbook_download'),
    ]
    return written + [
        (label, FeatureEvent.objects.filter(feature=key), 'user_id', 'day')
        for label, key in viewed
    ]


def _as_date(value):
    if isinstance(value, datetime):
        return value.astimezone(dt_timezone.utc).date() if timezone.is_aware(value) else value.date()
    return value


@staff_member_required
def engagement_dashboard(request):
    """Site dashboard: members, activity, feature usage, Anchor, plans, money, reach."""
    now = timezone.now()
    today = now.astimezone(dt_timezone.utc).date()
    since_30 = now - timedelta(days=30)
    day_cutoff = {n: today - timedelta(days=n - 1) for n in (1, 7, 30)}

    members = User.objects.filter(is_active=True, is_staff=False, is_superuser=False)
    member_ids = set(members.values_list('id', flat=True))
    total_members = len(member_ids)

    # ---- members and signups ------------------------------------------
    new_members = {n: members.filter(date_joined__gte=now - timedelta(days=n)).count()
                   for n in (1, 7, 30)}
    signup_counts = dict(
        members.filter(date_joined__gte=now - timedelta(days=30))
        .annotate(d=TruncDate('date_joined', tzinfo=dt_timezone.utc)).values('d')
        .annotate(n=Count('id')).values_list('d', 'n'))
    signup_days = [today - timedelta(days=i) for i in range(29, -1, -1)]
    signup_max = max(signup_counts.values(), default=0) or 1
    signups_chart = [
        {'day': d, 'count': signup_counts.get(d, 0),
         'height': round(100 * signup_counts.get(d, 0) / signup_max)}
        for d in signup_days
    ]

    # ---- feature usage, and who was active ----------------------------
    features = []
    active_days = defaultdict(set)   # user_id -> days with any activity (last 30)
    activity_30d = Counter()          # user_id -> rows in the last 30 days
    for label, qs, user_field, date_field in _feature_sources():
        qs = qs.filter(**{f'{user_field}__in': member_ids})
        cutoff = day_cutoff[30] if qs.model._meta.get_field(date_field).get_internal_type() == 'DateField' else since_30
        rows = [(uid, _as_date(when)) for uid, when in
                qs.filter(**{f'{date_field}__gte': cutoff}).values_list(user_field, date_field)]
        week = [(uid, d) for uid, d in rows if d >= day_cutoff[7]]
        for uid, d in rows:
            active_days[uid].add(d)
            activity_30d[uid] += 1
        features.append({
            'label': label,
            'uses_7d': len(week),
            'people_7d': len({uid for uid, _ in week}),
            'uses_30d': len(rows),
            'people_30d': len({uid for uid, _ in rows}),
            'people_ever': qs.values(user_field).distinct().count(),
        })
    for f in features:
        f['pct_30d'] = round(100 * f['people_30d'] / total_members) if total_members else 0
    features.sort(key=lambda f: (-f['people_30d'], -f['people_ever']))

    for uid, seen in members.filter(last_seen__gte=since_30).values_list('id', 'last_seen'):
        active_days[uid].add(_as_date(seen))
    active = {n: sum(1 for days in active_days.values() if max(days) >= day_cutoff[n])
              for n in (1, 7, 30)}
    dau_mau = round(100 * active[1] / active[30]) if active[30] else 0

    # ---- Anchor --------------------------------------------------------
    anchor_rows = list(CoachMessage.objects.filter(
        role='user', created_at__gte=since_30, session__user_id__in=member_ids)
        .values_list('session__user_id', 'session__trigger'))
    trigger_labels = dict(RecoveryCoachSession._meta.get_field('trigger').choices or [])
    by_trigger = Counter(t for _, t in anchor_rows)
    anchor_triggers = [
        {'label': trigger_labels.get(t, t), 'messages': n,
         'people': len({u for u, tt in anchor_rows if tt == t})}
        for t, n in by_trigger.most_common()
    ]

    # ---- plans and money -----------------------------------------------
    subs = [s for s in Subscription.objects.filter(user_id__in=member_ids).exclude(tier='free')
            if s.is_active()]
    plan_rows = Counter((s.get_tier_display(), 'trial' if s.status == 'trialing' else 'paid',
                         s.get_subscription_source_display()) for s in subs)
    plans = [{'tier': t, 'kind': k, 'source': src, 'count': n}
             for (t, k, src), n in sorted(plan_rows.items(), key=lambda kv: -kv[1])]
    paying_now = sum(1 for s in subs if s.status == 'active')
    trialing_now = sum(1 for s in subs if s.status == 'trialing')

    paid = Transaction.objects.filter(status='succeeded', amount__gt=0)
    court_paid = CourtReportPurchase.objects.filter(status='paid')
    gifts_paid = PremiumGift.objects.filter(status='paid')

    def money(qs, field, cents=False):
        total = qs.aggregate(t=Sum(field))['t'] or 0
        return (Decimal(total) / 100) if cents else Decimal(total)

    revenue_30d = (money(paid.filter(created_at__gte=since_30), 'amount')
                   + money(court_paid.filter(paid_at__gte=since_30), 'amount_cents', True)
                   + money(gifts_paid.filter(paid_at__gte=since_30), 'amount_cents', True))
    revenue_all = (money(paid, 'amount') + money(court_paid, 'amount_cents', True)
                   + money(gifts_paid, 'amount_cents', True))
    payments_30d = (paid.filter(created_at__gte=since_30).count()
                    + court_paid.filter(paid_at__gte=since_30).count()
                    + gifts_paid.filter(paid_at__gte=since_30).count())
    failed_payments_30d = Transaction.objects.filter(
        status='failed', created_at__gte=since_30).count()

    # ---- check-in mood -------------------------------------------------
    mood_labels = dict(DailyCheckIn._meta.get_field('mood').choices)
    mood_counts = dict(DailyCheckIn.objects.filter(user_id__in=member_ids, date__gte=day_cutoff[30])
                       .values('mood').annotate(n=Count('id')).values_list('mood', 'n'))
    mood_total = sum(mood_counts.values())
    moods = [{'label': label, 'count': mood_counts.get(value, 0),
              'pct': round(100 * mood_counts.get(value, 0) / mood_total) if mood_total else 0}
             for value, label in sorted(mood_labels.items(), reverse=True)]

    # ---- reach and content ---------------------------------------------
    from apps.blog.models import Post
    from apps.newsletter.models import Subscriber
    from apps.support_services.models import Meeting

    push_devices = dict(DeviceToken.objects.filter(active=True, user_id__in=member_ids)
                        .values('platform').annotate(n=Count('user', distinct=True))
                        .values_list('platform', 'n'))
    meetings = Meeting.objects.filter(is_active=True)
    reach = [
        ('Members with push on iOS', push_devices.get('ios', 0)),
        ('Members with push on Android', push_devices.get('android', 0)),
        ('Members with web push', push_devices.get('web', 0)),
        ('Newsletter subscribers', Subscriber.objects.filter(is_active=True).count()),
        ('Calculator milestone emails (confirmed)',
         CounterEmail.objects.filter(confirmed_at__isnull=False).count()),
        ('Members who set a sobriety date', members.filter(sobriety_date__isnull=False).count()),
    ]
    content = [
        ('Meetings in the directory', meetings.count()),
        ('AA meetings', meetings.filter(program='AA').count()),
        ('NA meetings', meetings.filter(program='NA').count()),
        ('Published blog posts', Post.objects.filter(status='published').count()),
        ('Gifts bought, not yet redeemed', gifts_paid.filter(redeemed_by__isnull=True).count()),
    ]

    # ---- people --------------------------------------------------------
    plan_by_user = {s.user_id: s.get_tier_display() for s in subs}
    recent_signups = list(members.order_by('-date_joined')[:12])
    for user in recent_signups:
        user.plan = plan_by_user.get(user.id, 'Free')
    top = activity_30d.most_common(10)
    top_users = User.objects.in_bulk([uid for uid, _ in top])
    most_active = [{'user': top_users[uid], 'actions': n, 'days': len(active_days[uid])}
                   for uid, n in top if uid in top_users]

    context = {
        'title': 'Site Dashboard',
        'now': now,
        'total_members': total_members,
        'new_members_1d': new_members[1],
        'new_members_7d': new_members[7],
        'new_members_30d': new_members[30],
        'signups_chart': signups_chart,
        'active_1d': active[1],
        'active_7d': active[7],
        'active_30d': active[30],
        'dau_mau': dau_mau,
        'features': features,
        'anchor_messages_30d': len(anchor_rows),
        'anchor_people_30d': len({u for u, _ in anchor_rows}),
        'anchor_triggers': anchor_triggers,
        'plans': plans,
        'paying_now': paying_now,
        'trialing_now': trialing_now,
        'revenue_30d': revenue_30d,
        'revenue_all': revenue_all,
        'payments_30d': payments_30d,
        'failed_payments_30d': failed_payments_30d,
        'moods': moods,
        'mood_total': mood_total,
        'reach': reach,
        'content': content,
        'recent_signups': recent_signups,
        'most_active': most_active,
    }
    return render(request, 'admin/engagement_dashboard.html', context)


@staff_member_required
def ab_test_results(request):
    from apps.accounts import trial_experiment
    """A/B Testing results dashboard"""

    # Get all tests with their results
    tests = ABTest.objects.all().order_by('-created_at')
    test_results = []

    for test in tests:
        results = ABTestingService.get_test_results(test.name)
        summary = None
        if test.name == trial_experiment.TEST_NAME:
            summary = trial_experiment.report()
        test_results.append({
            'test': test,
            'results': results,
            'is_running': test.is_running(),
            'trial_summary': summary,
        })

    context = {
        'test_results': test_results,
        'title': 'A/B Test Results',
    }

    return render(request, 'admin/ab_test_results.html', context)
