"""The coach's daily message limit resets at the member's own midnight.

It used to reset at midnight UTC (early evening in the US) while the app's
limit message and the AI coach page both said "midnight".
"""
from datetime import datetime, timezone as dt_timezone
from unittest import mock

from django.test import TestCase

from apps.accounts.coach_service import can_send_message, get_message_count_today
from apps.accounts.models import CoachMessage, RecoveryCoachSession as CoachSession, User


class CoachDailyResetTests(TestCase):
    def _user(self, tz):
        user = User.objects.create_user(username=f'u{tz[-4:]}'.replace('/', ''), password='x',
                                        email=f'{abs(hash(tz))}@example.com')
        user.timezone = tz
        user.save(update_fields=['timezone'])
        return user

    def _message_at(self, user, when):
        session = CoachSession.objects.create(user=user)
        msg = CoachMessage.objects.create(session=session, role='user', content='hi')
        CoachMessage.objects.filter(pk=msg.pk).update(created_at=when)

    def test_evening_message_still_counts_after_midnight_utc(self):
        """9 PM in Chicago on Dec 5 is 03:00 UTC on Dec 6. A message sent at
        6 PM Chicago time (00:00 UTC Dec 6 = same local day) and one sent at
        5 PM (23:00 UTC Dec 5) are both today's."""
        user = self._user('America/Chicago')
        self._message_at(user, datetime(2026, 12, 5, 23, 0, tzinfo=dt_timezone.utc))   # 5 PM local
        self._message_at(user, datetime(2026, 12, 6, 0, 30, tzinfo=dt_timezone.utc))   # 6:30 PM local
        now = datetime(2026, 12, 6, 3, 0, tzinfo=dt_timezone.utc)                      # 9 PM local
        with mock.patch('apps.accounts.coach_service.timezone.now', return_value=now):
            self.assertEqual(get_message_count_today(user), 2)

    def test_yesterdays_local_messages_do_not_count(self):
        user = self._user('America/Chicago')
        self._message_at(user, datetime(2026, 12, 5, 5, 0, tzinfo=dt_timezone.utc))    # 11 PM Dec 4 local
        now = datetime(2026, 12, 5, 18, 0, tzinfo=dt_timezone.utc)                     # noon Dec 5 local
        with mock.patch('apps.accounts.coach_service.timezone.now', return_value=now):
            self.assertEqual(get_message_count_today(user), 0)

    def test_no_stored_time_zone_keeps_utc(self):
        user = self._user('')
        self._message_at(user, datetime(2026, 12, 5, 23, 0, tzinfo=dt_timezone.utc))
        now = datetime(2026, 12, 6, 3, 0, tzinfo=dt_timezone.utc)
        with mock.patch('apps.accounts.coach_service.timezone.now', return_value=now):
            self.assertEqual(get_message_count_today(user), 0)

    def test_changing_time_zone_cannot_restart_the_count_forever(self):
        """Time zone comes from the browser. Hopping zones so that "midnight"
        has always just passed must not hand out unlimited messages."""
        user = self._user('America/Chicago')
        now = datetime(2026, 12, 5, 20, 0, tzinfo=dt_timezone.utc)
        with mock.patch('apps.accounts.coach_service.timezone.now', return_value=now):
            # Six routine messages in the last few hours: two days' worth.
            for hours_ago in (6, 5, 4, 3, 2, 1):
                self._message_at(user, now.replace(hour=20 - hours_ago))
            # A zone where local midnight is right now: none count as "today".
            user.timezone = 'Asia/Dubai'        # UTC+4, so 20:00 UTC is midnight local
            user.save(update_fields=['timezone'])
            self.assertEqual(get_message_count_today(user), 0)
            self.assertEqual(can_send_message(user), (False, 'upgrade_required'))

    def test_honest_member_across_midnight_is_not_blocked(self):
        """Three late at night, then the next day's three after midnight."""
        user = self._user('America/Chicago')
        for utc_hour in (3, 4, 5):   # 9, 10, 11 PM Dec 5 Chicago
            self._message_at(user, datetime(2026, 12, 6, utc_hour, 0, tzinfo=dt_timezone.utc))
        now = datetime(2026, 12, 6, 6, 30, tzinfo=dt_timezone.utc)      # 12:30 AM Dec 6 Chicago
        with mock.patch('apps.accounts.coach_service.timezone.now', return_value=now):
            self.assertEqual(get_message_count_today(user), 0)
            self.assertEqual(can_send_message(user), (True, None))

