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

    def test_focus_ring_leaves_text_fields_to_their_own_focus_style(self):
        main = (CSS / 'main.css').read_text()
        self.assertIn(':focus-visible:not(input, textarea, select)', main)
        self.assertRegex(main, r'input:is\([^)]*\[type="checkbox"\][^)]*\):focus-visible')

    def test_focus_ring_is_light_on_dark_surfaces(self):
        base = (CSS / 'base-inline.css').read_text()
        self.assertRegex(base, r':is\(footer,[^{]*\)\s*\{\s*--focus-ring:\s*#fff;')

    def test_member_footer_keeps_the_support_banner(self):
        base = (CSS / 'base-inline.css').read_text()
        self.assertNotIn('.site-footer--member .footer-support-banner', base)
