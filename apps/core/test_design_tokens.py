"""Global design tokens the member pages rely on: a 12px text floor and a
visible keyboard focus ring."""
from django.conf import settings
from django.test import SimpleTestCase

CSS = settings.BASE_DIR / 'static' / 'css'


class DesignTokenTest(SimpleTestCase):
    def test_tokens_and_focus_ring(self):
        main = (CSS / 'main.css').read_text()
        self.assertIn('--text-xs: 0.75rem;', main)
        self.assertEqual(main.count('--focus-ring:'), 2)  # light and dark
        self.assertRegex(main, r':focus-visible\s*\{[^}]*outline:\s*2px solid var\(--focus-ring\)')

    def test_no_text_under_12px_on_today(self):
        progress = (CSS / 'pages' / 'accounts__progress.css').read_text()
        self.assertNotIn('font-size: 0.7rem', progress)

    def test_no_misleading_faint_fallback(self):
        self.assertNotIn('#aaa', (CSS / 'pages' / 'accounts__onboarding.css').read_text())
        template = (settings.BASE_DIR / 'apps/accounts/templates/accounts/onboarding.html').read_text()
        self.assertNotIn('#aaa', template)
