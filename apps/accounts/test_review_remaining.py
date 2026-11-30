"""The last items from the Phase 3 review: notifications reachable from the
profile now that Library has the Alerts tab, no upgrade banner around a hard
day, Premium members not told Anchor is "free to try", and Anchor's context
built on the member's own calendar day."""
import re
from datetime import date, datetime, timedelta, timezone as dt_timezone
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts import coach_service
from apps.accounts.models import (
    CoachMessage, DailyCheckIn, Notification, RecoveryCoachSession, User,
)


def _member(tier='free'):
    user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
    user.subscription.tier = tier
    user.subscription.status = 'active'
    user.subscription.save()
    return User.objects.get(pk=user.pk)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class NotificationsFromTheProfileTest(TestCase):
    def setUp(self):
        self.user = _member()
        self.client.force_login(self.user)

    def profile(self):
        return self.client.get(reverse('accounts:profile', args=[self.user.username])).content.decode()

    def test_notifications_is_the_first_button_and_shows_the_unread_count(self):
        for i in range(2):
            Notification.objects.create(recipient=self.user, notification_type='follow',
                                        title=f'n{i}', message='m')
        html = self.profile()
        actions = html[html.index('class="profile-actions"'):]
        self.assertLess(actions.index(reverse('accounts:notifications')),
                        actions.index(reverse('accounts:edit_profile')))
        self.assertRegex(actions, r'Notifications\s*<span class="profile-notif-count">2 <span class="visually-hidden">unread</span></span>')

    def test_no_count_when_everything_is_read(self):
        self.assertNotIn('profile-notif-count', self.profile())

    def test_the_profile_tab_is_lit_on_the_notifications_page(self):
        html = self.client.get(reverse('accounts:notifications')).content.decode()
        tabs = html[html.index('id="nativeBottomTabs"'):]
        tab = re.search(r'<a [^>]*class="native-tab ([^"]*)" data-tab="profile"', tabs).group(1)
        self.assertIn('active', tab)

    def test_a_logged_out_open_request_goes_to_login(self):
        self.client.logout()
        response = self.client.post(reverse('accounts:coach_open_from_checkin', args=[1]))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('accounts:login'), response['Location'])


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class NoUpgradeBannerAroundAHardDayTest(TestCase):
    BANNER = '<div class="trial-countdown-banner'

    def setUp(self):
        self.user = _member('premium')
        sub = self.user.subscription
        sub.status = 'trialing'
        sub.trial_end = timezone.now() + timedelta(days=5)
        sub.stripe_subscription_id = ''
        sub.save()
        self.client.force_login(self.user)

    def page(self, name='accounts:progress'):
        return self.client.get(reverse(name)).content.decode()

    def checkin(self, days_ago, mood, craving):
        DailyCheckIn.objects.create(user=self.user, date=timezone.localdate() - timedelta(days=days_ago),
                                    mood=mood, craving_level=craving, energy_level=3)

    def test_a_trial_member_normally_sees_the_countdown(self):
        self.checkin(0, mood=4, craving=0)
        self.assertIn(self.BANNER, self.page())

    def test_not_on_the_day_of_a_hard_checkin(self):
        self.checkin(0, mood=1, craving=4)
        self.assertNotIn(self.BANNER, self.page())
        self.assertNotIn(self.BANNER, self.page('accounts:social_feed'))

    def test_not_the_morning_after_when_anchor_follows_up(self):
        self.checkin(1, mood=2, craving=0)
        self.assertNotIn(self.BANNER, self.page())

    def test_back_two_days_later(self):
        self.checkin(2, mood=1, craving=4)
        self.assertIn(self.BANNER, self.page())

    def test_not_on_craving_sos(self):
        self.assertNotIn(self.BANNER, self.page('core:craving_sos'))

    def test_not_inside_a_support_conversation(self):
        session = RecoveryCoachSession.objects.create(user=self.user, trigger='sos', is_active=True)
        CoachMessage.objects.create(session=session, role='assistant', content='I am here.')
        self.assertNotIn(self.BANNER, self.page('accounts:recovery_coach'))


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class PremiumMembersAreNotToldAnchorIsFreeToTryTest(TestCase):
    def nav(self, tier):
        self.client.force_login(_member(tier))
        return self.client.get(reverse('accounts:progress')).content.decode()

    def test_premium(self):
        html = self.nav('premium')
        self.assertNotIn('free to try', html)
        self.assertRegex(html, r'fa-robot"[^>]*></i>\s*Anchor\s*</a>')

    def test_free(self):
        self.assertIn('Anchor (free to try)', self.nav('free'))


class AnchorContextUsesTheMembersDayTest(TestCase):
    """10 PM on Oct 26 in Chicago is already Oct 27 in UTC."""
    NOW = datetime(2026, 10, 27, 3, 0, tzinfo=dt_timezone.utc)

    def context(self, user):
        with mock.patch('django.utils.timezone.now', return_value=self.NOW), \
                timezone.override('America/Chicago'):
            return coach_service.build_user_context(user)

    def test_days_sober_counts_to_the_members_today(self):
        user = _member()
        user.sobriety_date = date(2026, 10, 26)
        user.save()
        self.assertIn('(0 days sober)', self.context(user))

    def test_the_week_of_checkins_ends_on_the_members_today(self):
        user = _member()
        DailyCheckIn.objects.create(user=user, date=date(2026, 10, 19), mood=4,
                                    craving_level=0, energy_level=3)
        self.assertIn('Mon: 4', self.context(user))
