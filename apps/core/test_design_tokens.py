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

    def test_five_item_bottom_bar_fits_a_320px_screen(self):
        """Five labels only fit when a slot may be narrower than its label."""
        base = (CSS / 'base-inline.css').read_text()
        self.assertRegex(
            base, r'\.mobile-bottom-nav--member a\s*\{[^}]*flex:\s*1 1 auto;[^}]*min-width:\s*0;')

    def test_library_rows_fit_a_320px_screen(self):
        """A fixed 300px column is wider than the page on screens under 364px."""
        css = (settings.BASE_DIR / 'resources/static/resources/css/resources.css').read_text()
        self.assertNotIn('minmax(300px, 1fr)', css)
        self.assertIn('minmax(min(300px, 100%), 1fr)', css)

    def test_pinned_anchor_notice_clears_the_floating_sessions_button(self):
        """On phones a fixed 40px button sits at the top left of the chat page."""
        css = (CSS / 'pages' / 'accounts__recovery_coach.css').read_text()
        self.assertRegex(css, r'\.chat-main > \.anchor-notice\s*\{[^}]*margin:\s*0\.5rem 0\.75rem 0;')
        self.assertRegex(
            css, r'\.sidebar-toggle-btn\s*\{\s*display:\s*flex;\s*\}\s*'
                 r'body:not\(\.ios-native-app, \.android-native-app\) \.chat-main > \.anchor-notice\s*\{\s*margin-left:\s*68px;')

    def test_checkin_page_does_not_turn_the_anchor_cards_links_into_buttons(self):
        """The box's old button style caught "Call 988" and the conversation link."""
        css = (CSS / 'pages' / 'accounts__checkin_confirmation.css').read_text()
        self.assertNotRegex(css, r'\.ckdone-support a\b')
