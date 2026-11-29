"""Accessibility and first-run rules on the member pages: tap targets, the
compact member footer, and no Premium upsell before a streak exists."""
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import User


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
