"""engagement_report: runs on an empty and a populated database, writes
nothing, and never prints a member's name, username or email."""
from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import (
    CoachMessage, DailyCheckIn, DailyPledge, RecoveryCoachSession, User,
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
