"""Read-only engagement report: who fills in a profile, who uses Anchor and
the library, how counter-only members retain, and what payers touched first.

    python manage.py engagement_report

Prints aggregates only (no names, emails or usernames) and writes nothing.
"Members" are active, non-staff accounts. Retention is activity-based: a
member counts as back in week N if they did anything this report can see on
days 7N..7N+6 after signup (dates compared in UTC, so +/- one day of slop).
"""
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone as dt_timezone
from statistics import median

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.ab_testing import ABTestAssignment, ABTestConversion
from apps.accounts.court_models import CourtReportPurchase, MeetingAttendance
from apps.accounts.models import (
    CoachMessage, DailyCheckIn, DailyPledge, FeatureEvent, PostReaction,
    RecoveryCoachSession,
    SavedBadge, SocialPost, SocialPostComment, SupportMessage, User,
    UserConnection,
)
from apps.accounts.payment_models import Subscription, Transaction
from apps.accounts.plan_models import RelapsePreventionPlan
from apps.accounts.username_generator import is_default_username
from apps.journal.models import JournalEntry
from apps.support_services.models import UserBookmark
from resources.models import (
    AudioReminder, ProgramDayCompletion, ProgramEnrollment, ReflectionFavorite,
    WorksheetEntry,
)

EXEMPT_TRIGGERS = ('checkin_support', 'sos', 'followup')
COUNTER = ('check-in', 'pledge')
FREE_DAILY_CAP = 3

# Recorded views of a feature. They are reported beside the groups built
# from written rows (check-ins, posts, enrolments...), never mixed into them,
# so those groups stay comparable with the 2026-11-29 baseline. A 'visit' is
# only opening Today, and the rest are setup or limit markers.
EVENT_FEATURES = ('audio_play', 'reflection_view', 'program_day_view',
                  'library_view', 'sos_view', 'workbook_download')

NOT_TRACKED = [
    ('Worksheet opens / blank PDF downloads', 'only saved entries are stored.'),
    ('Onboarding steps', 'track_conversion() only records members assigned to the '
     'onboarding_flow test, and nothing calls get_variant() for it. Skipping the '
     'wizard also sets has_completed_onboarding, so that flag cannot tell '
     'finished from skipped.'),
    ('Trial start date', 'only trial_end is stored on Subscription.'),
]


def pct(n, d):
    return f'{n}/{d} ({(100 * n / d):.0f}%)' if d else f'{n}/0 (n/a)'


def as_date(value):
    if isinstance(value, datetime):
        return value.astimezone(dt_timezone.utc).date() if timezone.is_aware(value) else value.date()
    return value


class Command(BaseCommand):
    help = 'Read-only engagement, feature-adoption and conversion report (aggregates only).'

    def out(self, text=''):
        self.stdout.write(text)

    def head(self, title):
        self.out()
        self.out('=' * 72)
        self.out(title)
        self.out('=' * 72)

    def handle(self, *args, **options):
        self.now = timezone.now()
        self.today = self.now.date()
        members = list(
            User.objects.filter(is_active=True, is_staff=False, is_superuser=False)
            .values('id', 'username', 'first_name', 'avatar', 'bio', 'sobriety_date',
                    'recovery_stage', 'interests', 'pledge_reason', 'pledge_photo',
                    'is_profile_public', 'has_completed_onboarding', 'date_joined',
                    'last_seen'))
        self.members = {m['id']: m for m in members}
        self.joined = {m['id']: as_date(m['date_joined']) for m in members}
        self.activity = self.load_activity()
        self.visits = self.load_visits()
        self.views = self.load_views()

        self.out(f'MyRecoveryPal engagement report, {self.now:%Y-%m-%d %H:%M} UTC')
        self.out(f'Members (active, non-staff): {len(members)}')
        for days in (30, 90):
            cutoff = self.today - timedelta(days=days)
            self.out(f'  joined in the last {days} days: '
                     f'{sum(1 for d in self.joined.values() if d >= cutoff)}')

        self.profile(members)
        self.onboarding(members)
        self.anchor()
        self.resources()
        self.counter_only()
        self.conversion()
        self.feature_events()
        self.welcome_test()

        self.head('NOT TRACKED TODAY')
        for name, why in NOT_TRACKED:
            self.out(f'- {name}: {why}')

    # ---- data -----------------------------------------------------------

    def load_activity(self):
        """{user_id: {feature: sorted [date, ...]}} from every dated row we keep."""
        sources = [
            ('check-in', DailyCheckIn.objects, 'user_id', 'date'),
            ('pledge', DailyPledge.objects, 'user_id', 'date'),
            ('anchor', CoachMessage.objects.filter(role='user'), 'session__user_id', 'created_at'),
            ('post', SocialPost.objects, 'author_id', 'created_at'),
            ('comment', SocialPostComment.objects, 'author_id', 'created_at'),
            ('reaction', PostReaction.objects, 'user_id', 'created_at'),
            ('follow', UserConnection.objects.exclude(connection_type='block'),
             'follower_id', 'created_at'),
            ('message', SupportMessage.objects, 'sender_id', 'created_at'),
            ('journal', JournalEntry.objects, 'user_id', 'created_at'),
            ('program', ProgramEnrollment.objects, 'user_id', 'started_at'),
            ('program', ProgramDayCompletion.objects, 'enrollment__user_id', 'completed_on'),
            ('worksheet', WorksheetEntry.objects, 'user_id', 'created_at'),
            ('reflection favourite', ReflectionFavorite.objects, 'user_id', 'created_at'),
            ('audio reminder', AudioReminder.objects, 'user_id', 'created_at'),
            ('saved meeting', UserBookmark.objects, 'user_id', 'created_at'),
            ('court attendance', MeetingAttendance.objects, 'user_id', 'created_at'),
            ('relapse plan', RelapsePreventionPlan.objects, 'user_id', 'created_at'),
            ('medallion', SavedBadge.objects, 'user_id', 'created_at'),
        ]
        activity = defaultdict(lambda: defaultdict(list))
        for feature, qs, user_field, date_field in sources:
            for uid, when in qs.values_list(user_field, date_field):
                if uid in self.members and when is not None:
                    activity[uid][feature].append(as_date(when))
        for per_user in activity.values():
            for dates in per_user.values():
                dates.sort()
        return activity

    def load_visits(self):
        """{user_id: [day, ...]} for the one-a-day 'visit' row written by Today."""
        visits = defaultdict(list)
        for uid, day in FeatureEvent.objects.filter(feature='visit').values_list('user_id', 'day'):
            if uid in self.members:
                visits[uid].append(day)
        return visits

    def load_views(self):
        """{user_id: [day, ...]} for recorded feature views (EVENT_FEATURES)."""
        views = defaultdict(list)
        for uid, day in (FeatureEvent.objects.filter(feature__in=EVENT_FEATURES)
                         .values_list('user_id', 'day')):
            if uid in self.members:
                views[uid].append(day)
        return views

    def _between(self, days_by_user, uid, first_offset, last_offset):
        start = self.joined[uid] + timedelta(days=first_offset)
        end = self.joined[uid] + timedelta(days=last_offset)
        return any(start <= day <= end for day in days_by_user.get(uid, ()))

    def visited_between(self, uid, first_offset, last_offset):
        return self._between(self.visits, uid, first_offset, last_offset)

    def viewed_between(self, uid, first_offset, last_offset):
        return self._between(self.views, uid, first_offset, last_offset)

    def active_between(self, uid, first_offset, last_offset, features=None):
        start = self.joined[uid] + timedelta(days=first_offset)
        end = self.joined[uid] + timedelta(days=last_offset)
        for feature, dates in self.activity.get(uid, {}).items():
            if features is not None and feature not in features:
                continue
            if any(start <= d <= end for d in dates):
                return True
        return False

    def features_between(self, uid, first_offset, last_offset):
        return {f for f in self.activity.get(uid, {})
                if self.active_between(uid, first_offset, last_offset, {f})}

    # ---- sections -------------------------------------------------------

    def profile(self, members):
        self.head('1. PROFILE FIELDS')
        checks = [
            ('non-default username', lambda m: not is_default_username(m['username'])),
            ('first name', lambda m: bool(m['first_name'])),
            ('avatar', lambda m: bool(m['avatar'])),
            ('bio', lambda m: bool(m['bio'])),
            ('sobriety date', lambda m: bool(m['sobriety_date'])),
            ('recovery stage', lambda m: bool(m['recovery_stage'])),
            ('interests (1 or more)', lambda m: bool(m['interests'])),
            ('pledge reason', lambda m: bool(m['pledge_reason'])),
            ('pledge photo', lambda m: bool(m['pledge_photo'])),
            ('profile set to public', lambda m: m['is_profile_public']),
        ]
        recent_cutoff = self.today - timedelta(days=90)
        recent = [m for m in members if self.joined[m['id']] >= recent_cutoff]
        self.out(f'{"field":<26}{"all members":<20}joined last 90 days')
        for label, test in checks:
            self.out(f'{label:<26}{pct(sum(map(test, members)), len(members)):<20}'
                     f'{pct(sum(map(test, recent)), len(recent))}')
        self.out('Note: the wizard never asks for interests, a bio or an avatar; '
                 'those come only from Edit Profile.')

    def onboarding(self, members):
        self.head('2. ONBOARDING (3 steps: stage -> first name + date -> pledge reason)')
        done = sum(1 for m in members if m['has_completed_onboarding'])
        self.out(f'has_completed_onboarding: {pct(done, len(members))} '
                 '(includes members who pressed Skip)')
        self.out('What each step saves, all members (every field is optional):')
        steps = [
            ('step 1: recovery stage', lambda m: bool(m['recovery_stage'])),
            ('step 2: first name', lambda m: bool(m['first_name'])),
            ('step 2: sobriety date', lambda m: bool(m['sobriety_date'])),
            ('step 3: pledge reason', lambda m: bool(m['pledge_reason'])),
            ('step 3: pledge photo', lambda m: bool(m['pledge_photo'])),
        ]
        for label, test in steps:
            self.out(f'  {label:<26}{pct(sum(map(test, members)), len(members))}')
        left = [m for m in members if not m['has_completed_onboarding']]
        self.out(f'Left the wizard without finishing or skipping: {pct(len(left), len(members))}')
        stopped = Counter(
            'step 1 (no stage saved)' if not m['recovery_stage'] else
            'step 2 (stage saved, no first name)' if not m['first_name'] else
            'step 3 (stage and name saved)' for m in left)
        for label, n in sorted(stopped.items()):
            self.out(f'  stopped at {label:<38}{pct(n, len(left))}')
        self.out('  Estimate only: a member can press Continue with a step left blank.')

        self.out()
        self.out('Recorded A/B conversions, test "onboarding_flow":')
        assignments = Counter(ABTestAssignment.objects.filter(test__name='onboarding_flow')
                              .values_list('variant__name', flat=True))
        if not assignments:
            self.out('  no members were ever assigned, so no step conversions exist.')
            return
        conversions = Counter(ABTestConversion.objects
                              .filter(assignment__test__name='onboarding_flow')
                              .values_list('assignment__variant__name', 'conversion_type'))
        order = ['started_onboarding', 'completed_step_1', 'completed_step_2',
                 'completed_step_3', 'completed_step_4', 'completed_step_5',
                 'completed_onboarding', 'first_checkin', 'day_1_return', 'day_7_return']
        for variant, assigned in sorted(assignments.items()):
            self.out(f'  variant {variant}: {assigned} assigned')
            previous, worst = assigned, None
            for event in order:
                n = conversions.get((variant, event), 0)
                if not n and event not in ('started_onboarding', 'completed_onboarding'):
                    continue
                self.out(f'    {event:<24}{pct(n, assigned)}')
                if event.startswith(('started', 'completed')):
                    if worst is None or previous - n > worst[1]:
                        worst = (event, previous - n)
                    previous = n
            if worst:
                self.out(f'    biggest drop: before {worst[0]} ({worst[1]} members)')

    def anchor(self):
        self.head('3. ANCHOR (AI coach)')
        premium_ids = {s.user_id for s in Subscription.objects.all() if s.is_premium()}
        total = len(self.members)
        for days in (30, 90):
            since = self.now - timedelta(days=days)
            sessions = Counter(RecoveryCoachSession.objects
                               .filter(created_at__gte=since, user_id__in=self.members)
                               .values_list('trigger', flat=True))
            rows = list(CoachMessage.objects
                        .filter(role='user', created_at__gte=since,
                                session__user_id__in=self.members)
                        .values_list('session__user_id', 'session__trigger', 'created_at'))
            by_trigger = Counter(t for _, t, _ in rows)
            users_by_trigger = defaultdict(set)
            per_member = Counter()
            for uid, trigger, _ in rows:
                users_by_trigger[trigger].add(uid)
                per_member[uid] += 1
            self.out(f'Last {days} days:')
            self.out(f'  members who sent a message: {pct(len(per_member), total)}')
            if per_member:
                values = sorted(per_member.values())
                self.out(f'  messages per member who used it: mean '
                         f'{sum(values) / len(values):.1f}, median {median(values)}, '
                         f'max {values[-1]}')
            self.out(f'  {"trigger":<18}{"sessions":<10}{"member msgs":<13}members')
            for trigger in ('manual', 'checkin_support', 'followup', 'sos'):
                label = 'routine (manual)' if trigger == 'manual' else trigger
                self.out(f'  {label:<18}{sessions.get(trigger, 0):<10}'
                         f'{by_trigger.get(trigger, 0):<13}'
                         f'{len(users_by_trigger.get(trigger, ()))}')
            unanswered = (RecoveryCoachSession.objects
                          .filter(trigger='followup', created_at__gte=since,
                                  user_id__in=self.members)
                          .exclude(messages__role='user').distinct().count())
            self.out(f'  follow-ups Anchor sent that got no reply: '
                     f'{unanswered}/{sessions.get("followup", 0)}')
            cap_days = Counter()
            for uid, trigger, when in rows:
                if trigger not in EXEMPT_TRIGGERS and uid not in premium_ids:
                    cap_days[(uid, as_date(when))] += 1
            hit = {key for key, n in cap_days.items() if n >= FREE_DAILY_CAP}
            self.out(f'  free members who reached the {FREE_DAILY_CAP}-message cap (inferred, '
                     f'by today\'s plan): {len({u for u, _ in hit})} members on '
                     f'{len(hit)} member-days')
        ever = sum(1 for a in self.activity.values() if 'anchor' in a)
        self.out(f'Ever sent Anchor a message: {pct(ever, total)}')

    def resources(self):
        self.head('4. LIBRARY')
        total = len(self.members)
        enrollments = list(ProgramEnrollment.objects.filter(user_id__in=self.members)
                           .values_list('id', 'user_id', 'program_slug', 'completed_at'))
        days_done = Counter(ProgramDayCompletion.objects
                            .filter(enrollment__user_id__in=self.members)
                            .values_list('enrollment_id', flat=True))
        self.out(f'Program enrolments: {len(enrollments)} by '
                 f'{pct(len({e[1] for e in enrollments}), total)} of members')
        self.out(f'Lessons completed: {sum(days_done.values())}; enrolments with 1+ lesson: '
                 f'{pct(len(days_done), len(enrollments))}; programs finished: '
                 f'{sum(1 for e in enrollments if e[3])}')
        by_slug = defaultdict(lambda: [0, 0, 0])
        for enrollment_id, _, slug, _ in enrollments:
            by_slug[slug][0] += 1
            by_slug[slug][1] += 1 if days_done.get(enrollment_id) else 0
            by_slug[slug][2] += days_done.get(enrollment_id, 0)
        for slug, (n, started, lessons) in sorted(by_slug.items(), key=lambda kv: -kv[1][0]):
            self.out(f'  {slug:<34}enrolled {n:<5}did a lesson {started:<5}lessons {lessons}')

        def line(label, qs, user_field='user_id'):
            rows = list(qs.filter(**{f'{user_field}__in': self.members})
                        .values_list(user_field, flat=True))
            self.out(f'{label}: {len(rows)} by {pct(len(set(rows)), total)} of members')

        line('Worksheets saved', WorksheetEntry.objects)
        line('Reflections favourited (Premium only)', ReflectionFavorite.objects)
        line('Audio reminders set', AudioReminder.objects)
        line('Journal entries', JournalEntry.objects)
        line('Relapse prevention plans', RelapsePreventionPlan.objects)
        line('Medallions saved', SavedBadge.objects)
        line('Meetings saved', UserBookmark.objects)
        line('Court attendance logged', MeetingAttendance.objects)
        self.out('Audio plays, reflection views and workbook downloads: see section 7 '
                 '(recorded only from the date logging began).')

    def counter_only(self):
        self.head('5. COUNTER-ONLY MEMBERS AND RETENTION')
        total = len(self.members)
        groups = {'counter only': [], 'counter + other': [], 'other only': [], 'nothing': []}
        for uid in self.members:
            features = set(self.activity.get(uid, {}))
            has_counter = bool(features & set(COUNTER))
            has_other = bool(features - set(COUNTER))
            key = ('counter + other' if has_counter and has_other else
                   'counter only' if has_counter else
                   'other only' if has_other else 'nothing')
            groups[key].append(uid)
        self.out('Lifetime, by anything recorded:')
        for key, ids in groups.items():
            self.out(f'  {key:<18}{pct(len(ids), total)}')
        used = Counter(f for a in self.activity.values() for f in a)
        self.out('Members who ever used each feature:')
        for feature, n in used.most_common():
            self.out(f'  {feature:<22}{pct(n, total)}')

        self.out()
        self.out('Retention, grouped by what a member did in their first 7 days')
        self.out('(week 1 = any activity on days 7-13, week 4 = days 28-34):')
        cohorts = defaultdict(list)
        for uid in self.members:
            first_week = self.features_between(uid, 0, 6)
            has_counter = bool(first_week & set(COUNTER))
            has_other = bool(first_week - set(COUNTER))
            key = ('counter + other' if has_counter and has_other else
                   'counter only' if has_counter else
                   'other only' if has_other else 'nothing in week 0')
            cohorts[key].append(uid)
        self.out(f'  {"first 7 days":<20}{"members":<10}{"week 1":<18}week 4')
        for key in ('counter only', 'counter + other', 'other only', 'nothing in week 0'):
            ids = cohorts.get(key, [])
            w1_ids = [u for u in ids if (self.today - self.joined[u]).days >= 14]
            w4_ids = [u for u in ids if (self.today - self.joined[u]).days >= 35]
            w1 = sum(1 for u in w1_ids if self.active_between(u, 7, 13))
            w4 = sum(1 for u in w4_ids if self.active_between(u, 28, 34))
            self.out(f'  {key:<20}{len(ids):<10}{pct(w1, len(w1_ids)):<18}{pct(w4, len(w4_ids))}')
        self.out('Which other feature in the first 7 days goes with coming back in week 1:')
        for feature in sorted({f for a in self.activity.values() for f in a} - set(COUNTER)):
            ids = [u for u in self.members
                   if (self.today - self.joined[u]).days >= 14
                   and self.active_between(u, 0, 6, {feature})]
            if ids:
                back = sum(1 for u in ids if self.active_between(u, 7, 13))
                self.out(f'  {feature:<22}{pct(back, len(ids))}')
        self.out('Small groups: read these as counts, not rates. The groups above use '
                 'written rows only (check-ins, posts, enrolments and so on), as on '
                 '2026-11-29, so a member who only reads or listens still shows as '
                 '"counter only" or "nothing" there.')
        counter_users = [u for u in self.members
                         if self.active_between(u, 0, 6, set(COUNTER))]
        wrote_more = [u for u in counter_users
                      if self.features_between(u, 0, 6) - set(COUNTER)]
        self.out('First-week counter users who also used another feature:')
        self.out('  written rows only (comparable with the 2026-11-29 baseline): '
                 f'{pct(len(wrote_more), len(counter_users))}')
        began = FeatureEvent.objects.order_by('day').values_list('day', flat=True).first()
        if began is None:
            self.out('No visits or feature events have been recorded yet.')
        else:
            since = [u for u in counter_users if self.joined[u] >= began]
            more = [u for u in since
                    if self.features_between(u, 0, 6) - set(COUNTER) or self.viewed_between(u, 0, 6)]
            self.out(f'  counting recorded views too (joined on or after {began}): '
                     f'{pct(len(more), len(since))}')
            self.out(f'Visit and feature logging began {began}. Members who joined on or after '
                     'that date:')
            for label, first, last in (('week 1', 7, 13), ('week 4', 28, 34)):
                ids = [u for u in self.members
                       if self.joined[u] >= began and (self.today - self.joined[u]).days >= last + 1]
                back = sum(1 for u in ids if self.visited_between(u, first, last))
                self.out(f'Returned in {label} (any visit, days {first}-{last}): {pct(back, len(ids))}')
        for days in (7, 30):
            cutoff = self.now - timedelta(days=days)
            seen = sum(1 for m in self.members.values()
                       if m['last_seen'] and m['last_seen'] >= cutoff)
            self.out(f'last_seen within {days} days: {pct(seen, total)}')

    def conversion(self):
        self.head('6. FREE -> TRIAL -> PAID')
        total = len(self.members)
        subs = list(Subscription.objects.filter(user_id__in=self.members)
                    .values('user_id', 'tier', 'status', 'subscription_source', 'trial_end'))
        table = Counter((s['tier'], s['status'], s['subscription_source']) for s in subs)
        self.out('Subscriptions now (tier / status / source):')
        for (tier, status, source), n in sorted(table.items(), key=lambda kv: -kv[1]):
            self.out(f'  {tier:<10}{status:<12}{source:<8}{n}')
        ever_trial = {s['user_id'] for s in subs if s['trial_end']}
        payments = defaultdict(list)
        for uid, when, amount, kind in (Transaction.objects
                                        .filter(status='succeeded', amount__gt=0,
                                                user_id__in=self.members)
                                        .values_list('user_id', 'created_at', 'amount',
                                                     'transaction_type')):
            payments[uid].append((when, f'{kind} ${amount}'))
        for uid, when, cents in (CourtReportPurchase.objects
                                 .filter(status='paid', user_id__in=self.members)
                                 .values_list('user_id', 'paid_at', 'amount_cents')):
            payments[uid].append((when or self.now, f'court report ${cents / 100:.2f}'))
        paid_sub = {uid for uid, rows in payments.items()
                    if any(label.startswith('subscription') for _, label in rows)}
        self.out(f'Funnel: members {total} -> ever had a trial {pct(len(ever_trial), total)} '
                 f'-> paid a subscription {pct(len(paid_sub), total)}')
        self.out(f'  of those who had a trial, paid: {pct(len(paid_sub & ever_trial), len(ever_trial))}')
        self.out(f'Members with any successful payment: {len(payments)}')

        trial = Counter(ABTestConversion.objects
                        .filter(assignment__test__name='premium_trial_type')
                        .values_list('assignment__variant__name', 'conversion_type'))
        assigned = Counter(ABTestAssignment.objects.filter(test__name='premium_trial_type')
                           .values_list('variant__name', flat=True))
        if assigned:
            self.out('Trial-type test:')
            for variant, n in sorted(assigned.items()):
                events = ', '.join(f'{event} {trial.get((variant, event), 0)}' for event in
                                   ('started_trial', 'began_checkout', 'subscribed', 'converted_paid'))
                self.out(f'  {variant}: {n} assigned; {events}')

        self.out()
        self.out('What each payer had used before their first payment:')
        if not payments:
            self.out('  no successful payments recorded.')
        for index, (uid, rows) in enumerate(sorted(payments.items()), start=1):
            rows.sort(key=lambda row: row[0])
            first_when, first_label = rows[0]
            first_day = as_date(first_when)
            before = sorted(f for f, dates in self.activity.get(uid, {}).items()
                            if dates and dates[0] <= first_day)
            self.out(f'  payer {index}: first paid {first_label}, '
                     f'{(first_day - self.joined[uid]).days} days after signup, '
                     f'{len(rows)} payment(s); used before: {", ".join(before) or "nothing recorded"}')
        current = [s['user_id'] for s in subs
                   if s['tier'] != 'free' and s['status'] in ('active', 'trialing')]
        self.out('Features used by members on a paid tier or trial right now:')
        used = Counter(f for uid in current for f in self.activity.get(uid, {}))
        for feature, n in used.most_common():
            self.out(f'  {feature:<22}{pct(n, len(current))}')
        if not current:
            self.out('  nobody is on a paid tier or trial.')

    def feature_events(self):
        self.head('7. RECORDED FEATURE EVENTS (distinct members)')
        total = len(self.members)
        cutoff = self.today - timedelta(days=30)
        ever, recent = defaultdict(set), defaultdict(set)
        for uid, feature, day in FeatureEvent.objects.values_list('user_id', 'feature', 'day'):
            if uid not in self.members:
                continue
            ever[feature].add(uid)
            if day >= cutoff:
                recent[feature].add(uid)
        if not ever:
            self.out('  none recorded yet.')
            return
        self.out(f'  {"feature":<22}{"last 30 days":<18}since logging began')
        for feature in sorted(ever, key=lambda f: -len(ever[f])):
            self.out(f'  {feature:<22}{pct(len(recent[feature]), total):<18}{pct(len(ever[feature]), total)}')

    def welcome_test(self):
        self.head('8. WELCOME TEST (welcome_flow: welcome screen + setup list vs straight to Today)')
        arms = defaultdict(list)
        for uid, variant in (ABTestAssignment.objects.filter(test__name='welcome_flow')
                             .values_list('user_id', 'variant__name')):
            if uid in self.members:
                arms[variant].append(uid)
        if not arms:
            self.out('welcome_flow has no members assigned yet.')
            return
        self.out(f'  {"arm":<10}{"members":<9}{"chose a name":<16}{"start date":<16}'
                 f'{"nothing in 7 days":<20}week-1 visit')
        for variant in sorted(arms):
            ids = arms[variant]
            named = sum(1 for u in ids if not is_default_username(self.members[u]['username']))
            dated = sum(1 for u in ids if self.members[u]['sobriety_date'])
            week_old = [u for u in ids if (self.today - self.joined[u]).days >= 7]
            idle = sum(1 for u in week_old
                       if not self.active_between(u, 0, 6) and not self.viewed_between(u, 0, 6))
            two_weeks_old = [u for u in ids if (self.today - self.joined[u]).days >= 14]
            back = sum(1 for u in two_weeks_old if self.visited_between(u, 7, 13))
            self.out(f'  {variant:<10}{len(ids):<9}{pct(named, len(ids)):<16}{pct(dated, len(ids)):<16}'
                     f'{pct(idle, len(week_old)):<20}{pct(back, len(two_weeks_old))}')
        self.out('Small arms: read these as counts. "Nothing in 7 days" is no written row and no '
                 'recorded view in the first week; opening Today alone does not count as something.')
