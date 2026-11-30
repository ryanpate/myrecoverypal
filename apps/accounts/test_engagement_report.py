"""engagement_report: runs on an empty and a populated database, writes
nothing, and never prints a member's name, username or email."""
from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import (
    CoachMessage, DailyCheckIn, DailyPledge, FeatureEvent, RecoveryCoachSession, User,
)
from apps.accounts.payment_models import Subscription, Transaction
from resources.models import ProgramDayCompletion, ProgramEnrollment


def run():
    out = StringIO()
    call_command('engagement_report', stdout=out)
    return out.getvalue()


class EngagementReportTest(TestCase):
    def member(self, username, days_ago, **fields):
        user = User.objects.create_user(
            username=username, email=f'{username.lower()}@example.com', password='pw', **fields)
        User.objects.filter(pk=user.pk).update(
            date_joined=timezone.now() - timedelta(days=days_ago))
        user.refresh_from_db()
        return user

    def test_empty_database(self):
        self.assertIn('Members (active, non-staff): 0', run())

    def test_populated(self):
        today = timezone.now().date()
        counter = self.member('Friend1234', 40)
        for offset in (40, 39, 32, 10):
            DailyCheckIn.objects.create(user=counter, date=today - timedelta(days=offset), mood=3, craving_level=1, energy_level=3)
        DailyPledge.objects.create(user=counter, date=today - timedelta(days=40))

        explorer = self.member('SecretHandle', 40, first_name='Privatename', bio='hello')
        DailyPledge.objects.create(user=explorer, date=today - timedelta(days=39))
        enrollment = ProgramEnrollment.objects.create(user=explorer, program_slug='first-30-days')
        ProgramEnrollment.objects.filter(pk=enrollment.pk).update(
            started_at=timezone.now() - timedelta(days=38))
        ProgramDayCompletion.objects.create(
            enrollment=enrollment, day=1, completed_on=today - timedelta(days=38))
        session = RecoveryCoachSession.objects.create(user=explorer)
        for _ in range(3):
            CoachMessage.objects.create(session=session, role='user', content='private words')
        sub, _ = Subscription.objects.get_or_create(user=explorer)
        Transaction.objects.create(
            user=explorer, subscription=sub, status='succeeded', amount='9.99')

        self.member('Brave5678', 3)
        staff = self.member('Admin', 100)
        User.objects.filter(pk=staff.pk).update(is_staff=True)

        before = User.objects.count(), DailyCheckIn.objects.count(), CoachMessage.objects.count()
        report = run()
        after = User.objects.count(), DailyCheckIn.objects.count(), CoachMessage.objects.count()
        self.assertEqual(before, after)

        self.assertIn('Members (active, non-staff): 3', report)
        self.assertIn('non-default username      1/3 (33%)', report)
        self.assertIn('no members were ever assigned', report)
        self.assertIn('first-30-days', report)
        self.assertIn('1 members on 1 member-days', report)
        self.assertIn('payer 1: first paid subscription $9.99', report)
        self.assertIn('NOT TRACKED TODAY', report)
        for private in ('SecretHandle', 'Privatename', 'example.com', 'private words', 'hello'):
            self.assertNotIn(private, report)

    def test_recorded_events(self):
        today = timezone.now().date()
        visitor = self.member('Friend1234', 40)
        only_looks = self.member('Brave5678', 40)
        FeatureEvent.objects.create(user=only_looks, feature='visit', day=today - timedelta(days=39))
        self.member('Steady9012', 40)
        for days_ago in (40, 32):                       # signup day, then day 8
            FeatureEvent.objects.create(user=visitor, feature='visit', day=today - timedelta(days=days_ago))
        FeatureEvent.objects.create(user=visitor, feature='reflection_view', slug='ask-what-not-why',
                                    day=today - timedelta(days=40))
        report = run()
        self.assertIn('Returned in week 1 (any visit, days 7-13): 1/3 (33%)', report)
        self.assertIn('Returned in week 4 (any visit, days 28-34): 0/3 (0%)', report)
        # section 7: none in the last 30 days, one member since logging began
        self.assertRegex(report, r'reflection_view\s+0/3 \(0%\)\s+1/3 \(33%\)')
        self.assertIn(f'Visit and feature logging began {today - timedelta(days=40)}', report)
        # Baseline groups use written rows only, as on 2026-11-29.
        self.assertRegex(report, r'nothing\s+3/3')   # views do not change the baseline groups
        self.assertNotIn('ask-what-not-why', report)

    def test_before_any_event_is_recorded(self):
        self.member('Friend1234', 40)
        self.assertIn('No visits or feature events have been recorded yet.', run())

    def test_counter_users_who_used_something_else_is_reported_both_ways(self):
        today = timezone.now().date()
        reader = self.member('Friend1234', 40)
        DailyPledge.objects.create(user=reader, date=today - timedelta(days=40))
        FeatureEvent.objects.create(user=reader, feature='reflection_view', slug='x',
                                    day=today - timedelta(days=40))
        report = run()
        self.assertIn('written rows only (comparable with the 2026-11-29 baseline): 0/1 (0%)', report)
        self.assertIn(f'counting recorded views too (joined on or after {today - timedelta(days=40)}): 1/1 (100%)',
                      report)

    def test_welcome_test_section(self):
        from apps.accounts import welcome
        from apps.accounts.ab_testing import ABTestAssignment
        test = welcome.setup_test()
        today = timezone.now().date()
        chooser = self.member('SteadyHeron', 20, sobriety_date=today - timedelta(days=30))
        idle = self.member('Friend1234', 20)
        control = self.member('Brave5678', 20)
        for user, arm in ((chooser, 'welcome'), (idle, 'welcome'), (control, 'control')):
            ABTestAssignment.objects.create(user=user, test=test, variant=test.variants.get(name=arm))
        DailyPledge.objects.create(user=chooser, date=today - timedelta(days=20))
        FeatureEvent.objects.create(user=chooser, feature='visit', day=today - timedelta(days=12))
        report = run()
        section = report[report.index('WELCOME TEST'):]
        self.assertRegex(section, r'welcome\s+2\s+1/2 \(50%\)\s+1/2 \(50%\)\s+1/2 \(50%\)\s+1/2 \(50%\)')
        self.assertRegex(section, r'control\s+1\s+0/1 \(0%\)\s+0/1 \(0%\)\s+1/1 \(100%\)\s+0/1 \(0%\)')

    def test_welcome_test_section_before_the_test_starts(self):
        self.assertIn('welcome_flow has no members assigned yet.', run())
