from datetime import timedelta
from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.event_models import FeatureEvent
from apps.accounts.models import DailyCheckIn, SocialPost, User
from apps.accounts.payment_models import Subscription, Transaction


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class AdminDashboardTests(TestCase):
    def setUp(self):
        self.url = reverse('admin_engagement_dashboard')
        self.staff = User.objects.create_user(
            'staffer', 'staff@example.com', 'pw-12345', is_staff=True)
        self.alice = User.objects.create_user('alice', 'alice@example.com', 'pw-12345')
        self.bob = User.objects.create_user('bob', 'bob@example.com', 'pw-12345')
        old = timezone.now() - timedelta(days=60)
        User.objects.filter(pk=self.bob.pk).update(date_joined=old)

    def get(self):
        self.client.force_login(self.staff)
        return self.client.get(self.url)

    def feature(self, response, label):
        return next(f for f in response.context['features'] if f['label'] == label)

    def test_non_staff_cannot_see_it(self):
        self.client.force_login(self.alice)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)

    def test_counts_members_not_staff(self):
        response = self.get()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['total_members'], 2)
        self.assertEqual(response.context['new_members_30d'], 1)

    def test_feature_usage_counts_rows_and_people(self):
        today = timezone.localdate()
        DailyCheckIn.objects.create(user=self.alice, date=today, mood=4, craving_level=0, energy_level=3)
        DailyCheckIn.objects.create(user=self.alice, date=today - timedelta(days=1),
                                    mood=3, craving_level=0, energy_level=3)
        DailyCheckIn.objects.create(user=self.bob, date=today - timedelta(days=20),
                                    mood=2, craving_level=0, energy_level=3)
        DailyCheckIn.objects.create(user=self.staff, date=today, mood=5, craving_level=0, energy_level=3)
        FeatureEvent.objects.create(user=self.bob, feature='audio_play', slug='x', day=today)

        response = self.get()
        checkins = self.feature(response, 'Daily check-ins')
        self.assertEqual(checkins['uses_7d'], 2)
        self.assertEqual(checkins['people_7d'], 1)
        self.assertEqual(checkins['people_30d'], 2)
        self.assertEqual(checkins['people_ever'], 2)
        self.assertEqual(self.feature(response, 'Guided audio plays')['people_7d'], 1)
        self.assertEqual(response.context['active_7d'], 2)

    def test_revenue_and_plans(self):
        Subscription.objects.update_or_create(
            user=self.alice, defaults={'tier': 'premium', 'status': 'active'})
        Subscription.objects.update_or_create(
            user=self.bob, defaults={'tier': 'free', 'status': 'active'})
        Transaction.objects.create(user=self.alice, status='succeeded', amount=Decimal('59.99'))
        Transaction.objects.create(user=self.alice, status='failed', amount=Decimal('9.99'))

        response = self.get()
        self.assertEqual(response.context['paying_now'], 1)
        self.assertEqual(response.context['revenue_30d'], Decimal('59.99'))
        self.assertContains(response, '$59.99')

    def test_page_renders_with_a_post(self):
        SocialPost.objects.create(author=self.alice, content='hello')
        response = self.get()
        self.assertEqual(self.feature(response, 'Feed posts')['people_ever'], 1)
        self.assertContains(response, 'Feature usage')
