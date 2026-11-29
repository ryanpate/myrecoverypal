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

    def test_never_raises_and_does_not_break_the_callers_transaction(self):
        with transaction.atomic():
            with mock.patch.object(
                    FeatureEvent.objects, 'get_or_create', side_effect=IntegrityError):
                self.assertFalse(record(self.user, 'visit'))
            User.objects.filter(pk=self.user.pk).update(bio='still works')
        self.assertEqual(User.objects.get(pk=self.user.pk).bio, 'still works')
