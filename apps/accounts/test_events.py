"""FeatureEvent logging: one row per member, feature, slug and local day,
and a recorder that can never break the page that calls it."""
from unittest import mock

from django.contrib.auth.models import AnonymousUser
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from apps.accounts.events import record
from apps.accounts.models import FeatureEvent, User


class RecordTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')

    def test_one_row_per_member_feature_slug_day(self):
        self.assertTrue(record(self.user, 'audio_play', 'urge-surfing'))
        self.assertFalse(record(self.user, 'audio_play', 'urge-surfing'))
        self.assertEqual(FeatureEvent.objects.count(), 1)
        self.assertEqual(FeatureEvent.objects.get().day, timezone.localdate())

    def test_a_different_slug_is_a_different_row(self):
        record(self.user, 'audio_play', 'urge-surfing')
        self.assertTrue(record(self.user, 'audio_play', 'body-scan'))
        self.assertEqual(FeatureEvent.objects.count(), 2)

    def test_anonymous_and_unknown_feature_are_ignored(self):
        self.assertFalse(record(AnonymousUser(), 'visit'))
        self.assertFalse(record(None, 'visit'))
        self.assertFalse(record(self.user, 'not_a_feature'))
        self.assertEqual(FeatureEvent.objects.count(), 0)

    def test_an_overlong_slug_is_cut_not_rejected(self):
        self.assertTrue(record(self.user, 'program_day_view', 'x' * 300))
        self.assertEqual(len(FeatureEvent.objects.get().slug), 120)

    def test_a_dropped_connection_is_not_swallowed(self):
        """The request middleware retries OperationalError / InterfaceError.
        Swallowing one here would leave a broken transaction for the view."""
        from django.db import InterfaceError, OperationalError
        for error in (OperationalError, InterfaceError):
            with mock.patch.object(FeatureEvent.objects, 'get_or_create', side_effect=error):
                with self.assertRaises(error):
                    record(self.user, 'visit')

    def test_never_raises_and_does_not_break_the_callers_transaction(self):
        with transaction.atomic():
            with mock.patch.object(
                    FeatureEvent.objects, 'get_or_create', side_effect=IntegrityError):
                self.assertFalse(record(self.user, 'visit'))
            User.objects.filter(pk=self.user.pk).update(bio='still works')
        self.assertEqual(User.objects.get(pk=self.user.pk).bio, 'still works')


from django.test import override_settings  # noqa: E402
from django.urls import reverse  # noqa: E402

from apps.accounts.models import CoachMessage, RecoveryCoachSession  # noqa: E402


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class CallSiteTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        self.client.force_login(self.user)

    def count(self, feature):
        return FeatureEvent.objects.filter(user=self.user, feature=feature).count()

    def test_opening_today_records_one_visit_a_day(self):
        self.client.get(reverse('accounts:progress'))
        self.client.get(reverse('accounts:progress'))
        self.assertEqual(self.count('visit'), 1)

    def test_craving_sos_records_for_members_and_works_signed_out(self):
        self.client.get(reverse('core:craving_sos'))
        self.assertEqual(self.count('sos_view'), 1)
        self.client.logout()
        self.assertEqual(self.client.get(reverse('core:craving_sos')).status_code, 200)
        self.assertEqual(FeatureEvent.objects.count(), 1)

    def test_hitting_the_free_anchor_limit_is_recorded(self):
        session = RecoveryCoachSession.objects.create(user=self.user)
        for _ in range(3):
            CoachMessage.objects.create(session=session, role='user', content='hi')
        response = self.client.post(
            reverse('accounts:coach_send_message'), {'session_id': session.id, 'message': 'one more'})
        self.assertEqual(response.status_code, 429)
        self.assertEqual(self.count('anchor_cap_hit'), 1)

    def test_the_upgrade_card_on_the_anchor_page_is_recorded(self):
        session = RecoveryCoachSession.objects.create(user=self.user)
        for _ in range(3):
            CoachMessage.objects.create(session=session, role='user', content='hi')
        self.client.get(reverse('accounts:recovery_coach'))
        self.assertEqual(self.count('anchor_cap_hit'), 1)

    def test_anchor_page_under_the_limit_records_no_cap_hit(self):
        self.client.get(reverse('accounts:recovery_coach'))
        self.assertEqual(self.count('anchor_cap_hit'), 0)
