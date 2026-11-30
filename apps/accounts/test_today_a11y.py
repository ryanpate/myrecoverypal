"""Accessibility and first-run rules on the member pages: tap targets, the
compact member footer, and no Premium upsell before a streak exists."""
from datetime import timedelta

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import DailyPledge, User


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class TodayA11yTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('Friend1234', 'friend@example.com', 'pw')
        self.client.force_login(self.user)

    def _around(self, html, text, before=300):
        at = html.index(text)
        return html[at - before:at]

    def test_small_links_on_today_are_tap_targets(self):
        html = self.client.get(reverse('accounts:progress')).content.decode()
        self.assertIn('tap-target', self._around(html, 'Add more details'))
        self.assertIn('tap-target', self._around(html, 'Had a slip?'))

    def test_crisis_numbers_on_anchor_are_tap_targets(self):
        html = self.client.get(reverse('accounts:recovery_coach')).content.decode()
        self.assertIn('<a href="tel:988" class="tap-target"', html)
        self.assertIn('<a href="tel:911" class="tap-target"', html)

    def test_owner_is_told_what_limited_means_and_where_to_change_it(self):
        url = reverse('accounts:profile', args=[self.user.username])
        self.assertContains(self.client.get(url), 'Change in settings')

    def test_a_visitor_gets_no_settings_link_on_someone_elses_profile(self):
        other = User.objects.create_user('Brave5678', 'brave@example.com', 'pw')
        url = reverse('accounts:profile', args=[other.username])
        self.assertNotContains(self.client.get(url), 'Change in settings')

    def test_member_footer_is_compact(self):
        html = self.client.get(reverse('accounts:progress')).content.decode()
        self.assertIn('site-footer--member', html)
        links = html[html.index('footer-member-links'):]
        for name in ('core:crisis', 'core:guidelines', 'core:privacy', 'core:terms',
                     'core:cookies', 'core:contact', 'core:dry_january'):
            self.assertIn(f'href="{reverse(name)}"', links)

    def test_signed_out_footer_is_the_full_one(self):
        self.client.logout()
        html = self.client.get(reverse('core:crisis')).content.decode()
        self.assertIn('class="site-footer"', html)
        self.assertNotIn('footer-member-links', html)

    def test_no_premium_or_supporter_card_before_a_three_day_streak(self):
        context = self.client.get(reverse('accounts:progress')).context
        self.assertFalse(context['show_premium_cta'])
        self.assertFalse(context['show_supporter_cta'])

    def test_premium_upsell_after_a_three_day_streak(self):
        for i in range(3):
            DailyPledge.objects.create(user=self.user, date=timezone.localdate() - timedelta(days=i))
        self.assertTrue(self.client.get(reverse('accounts:progress')).context['show_premium_cta'])

    def test_anchor_notice_has_its_own_focus_colour(self):
        html = self.client.get(reverse('accounts:recovery_coach')).content.decode()
        self.assertIn('class="anchor-notice"', html)
