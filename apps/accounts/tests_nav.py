# apps/accounts/tests_nav.py
"""Tests for the nav reorganization (top nav + dropdown + mobile slide-out + tab partials)."""
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

User = get_user_model()


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class MedallionsTabNavTest(TestCase):
    """Both medallions pages render the same tab navigation."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='med_user', email='med@example.com', password='pw'
        )
        self.client.login(username='med_user', password='pw')

    def test_my_medallions_page_has_tab_nav(self):
        resp = self.client.get(reverse('accounts:my_medallions'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'medallions-tab-nav')
        self.assertContains(resp, 'My Medallions')
        self.assertContains(resp, 'Create New')

    def test_create_medallion_page_has_tab_nav(self):
        resp = self.client.get(reverse('accounts:milestone_badge_creator'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'medallions-tab-nav')
        self.assertContains(resp, 'My Medallions')
        self.assertContains(resp, 'Create New')

    def test_my_medallions_tab_marked_active_on_its_page(self):
        resp = self.client.get(reverse('accounts:my_medallions'))
        self.assertContains(resp, 'medallions-tab-nav__link--active')
        content = resp.content.decode('utf-8')
        active_idx = content.find('medallions-tab-nav__link--active')
        nearby = content[active_idx:active_idx + 400]
        self.assertIn('My Medallions', nearby)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False,
                   SHOW_GROUPS_CHALLENGES_SPONSORS=True)  # tab nav only exists when groups are shown
class CommunityTabNavTest(TestCase):
    """Both community and groups pages render the same tab navigation."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='comm_user', email='comm@example.com', password='pw'
        )
        self.client.login(username='comm_user', password='pw')

    def test_community_page_has_tab_nav(self):
        resp = self.client.get(reverse('accounts:community'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'community-tab-nav')
        self.assertContains(resp, 'Members')
        self.assertContains(resp, 'Groups')

    def test_groups_page_has_tab_nav(self):
        resp = self.client.get(reverse('accounts:groups_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'community-tab-nav')
        self.assertContains(resp, 'Members')
        self.assertContains(resp, 'Groups')

    def test_community_tab_active_on_community_page(self):
        resp = self.client.get(reverse('accounts:community'))
        self.assertContains(resp, 'community-tab-nav__link--active')
        content = resp.content.decode('utf-8')
        active_idx = content.find('community-tab-nav__link--active')
        nearby = content[active_idx:active_idx + 400]
        self.assertIn('Members', nearby)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class TopNavCourtComplianceTest(TestCase):
    """Court Compliance pill is visible in the top nav for all authenticated users."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='nav_user', email='nav@example.com', password='pw'
        )
        self.client.login(username='nav_user', password='pw')

    def test_court_compliance_pill_in_top_nav(self):
        resp = self.client.get(reverse('accounts:social_feed'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'court-cta')
        self.assertContains(resp, 'Court Compliance')
        self.assertContains(resp, 'fa-gavel')

    def test_court_pill_links_to_public_landing_for_non_court_user(self):
        resp = self.client.get(reverse('accounts:social_feed'))
        self.assertContains(resp, '/court-ordered-meeting-tracker/')

    def test_court_pill_links_to_dashboard_for_court_user(self):
        self.user.subscription.tier = 'court'
        self.user.subscription.status = 'active'
        self.user.subscription.save()
        resp = self.client.get(reverse('accounts:social_feed'))
        content = resp.content.decode('utf-8')
        cta_idx = content.find('court-cta')
        nearby = content[max(0, cta_idx - 200):cta_idx + 400]
        self.assertIn('/accounts/court/', nearby)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class DropdownReorgTest(TestCase):
    """Desktop user dropdown has 3 labeled sections and no duplicate/removed items."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='drop_user', email='drop@example.com', password='pw'
        )
        self.client.login(username='drop_user', password='pw')

    def test_dropdown_has_three_section_labels(self):
        resp = self.client.get(reverse('accounts:social_feed'))
        content = resp.content.decode('utf-8')
        self.assertIn('user-dropdown-section-label', content)
        self.assertIn('My Recovery', content)
        self.assertIn('Community', content)
        self.assertIn('Account', content)

    def test_dropdown_does_not_contain_myrecoverycircle(self):
        """MyRecoveryCircle is the brand name used elsewhere (page titles, landing
        pages), but must not appear as a duplicate link in the nav surfaces."""
        resp = self.client.get(reverse('accounts:social_feed'))
        content = resp.content.decode('utf-8')
        # Scope the assertion to the nav region (between <nav...> and </nav>)
        nav_start = content.find('<nav')
        nav_end = content.rfind('</nav>')
        nav_html = content[nav_start:nav_end + 6] if nav_start >= 0 else ''
        self.assertNotIn('MyRecoveryCircle', nav_html,
                         'MyRecoveryCircle link should be removed from nav (it duplicates Feed)')

    def test_dropdown_does_not_contain_install_app_link(self):
        resp = self.client.get(reverse('accounts:social_feed'))
        self.assertNotContains(resp, '>Install App<')

    def test_dropdown_does_not_contain_separate_create_medallion(self):
        resp = self.client.get(reverse('accounts:social_feed'))
        content = resp.content.decode('utf-8')
        dropdown_start = content.find('user-dropdown')
        # Find the matching end of the user-dropdown container (rough heuristic)
        dropdown_end = content.find('notification-dropdown', dropdown_start)
        if dropdown_end == -1:
            dropdown_end = dropdown_start + 5000
        dropdown_html = content[dropdown_start:dropdown_end]
        self.assertNotIn('Create Medallion', dropdown_html)

    def test_dropdown_contains_court_compliance_for_all_users(self):
        resp = self.client.get(reverse('accounts:social_feed'))
        content = resp.content.decode('utf-8')
        # Court Compliance appears in top nav AND in dropdown (at least 2 occurrences)
        self.assertGreaterEqual(content.count('Court Compliance'), 2)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class MobileSlideOutReorgTest(TestCase):
    """Mobile slide-out menu uses the same labeled sections as the desktop dropdown."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='mob_user', email='mob@example.com', password='pw'
        )
        self.client.login(username='mob_user', password='pw')

    def test_mobile_menu_has_my_recovery_section(self):
        resp = self.client.get(reverse('accounts:social_feed'))
        content = resp.content.decode('utf-8')
        self.assertIn('mobile-menu-label', content)
        self.assertIn('My Recovery', content)

    def test_mobile_menu_no_install_app_no_myrecoverycircle(self):
        """Neither legacy nav item should appear in the nav surfaces."""
        resp = self.client.get(reverse('accounts:social_feed'))
        content = resp.content.decode('utf-8')
        nav_start = content.find('<nav')
        nav_end = content.rfind('</nav>')
        nav_html = content[nav_start:nav_end + 6] if nav_start >= 0 else ''
        self.assertNotIn('MyRecoveryCircle', nav_html)
        self.assertNotIn('>Install App<', nav_html)


def _region(content, start_marker, end_marker):
    """Slice the HTML from start_marker to the next end_marker."""
    start = content.find(start_marker)
    assert start >= 0, f'{start_marker!r} not found'
    return content[start:content.find(end_marker, start)]


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class SimplifiedNavTest(TestCase):
    """Nav is centred on what people actually use (2026-09-26 usage data):
    Today, Meetings, Community, Tools. Low-use items (Shop, Anchor, Check-in,
    Challenges) moved out of the primary slots."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='simple_nav', email='simple@example.com', password='pw'
        )
        self.client.login(username='simple_nav', password='pw')
        self.content = self.client.get(reverse('accounts:progress')).content.decode()

    def test_top_nav_primary_items(self):
        top = _region(self.content, 'id="navLinks"', '</ul>\n            </div>')
        for label, url in [('Today', reverse('accounts:progress')),
                           ('Meetings', reverse('support_services:meeting_list')),
                           ('Community', reverse('accounts:social_feed'))]:
            self.assertIn(f'>{label}<', top)
            self.assertIn(f'href="{url}"', top)
        self.assertIn('Tools', top)
        self.assertIn('court-cta', top)

    def test_top_nav_drops_low_use_items(self):
        top = _region(self.content, 'id="navLinks"', '</ul>\n            </div>')
        self.assertNotIn('>Shop<', top)
        self.assertNotIn('Try Anchor AI', top)
        self.assertNotIn('>Check-in<', top)

    def test_tools_dropdown_keeps_moved_items_reachable(self):
        top = _region(self.content, 'id="navLinks"', '</ul>\n            </div>')
        for url in [reverse('accounts:recovery_coach'),
                    reverse('store:product_list'),
                    reverse('accounts:milestone_badge_creator'),
                    reverse('accounts:relapse_plan'),
                    reverse('resources:list'),
                    reverse('core:crisis')]:
            self.assertIn(f'href="{url}"', top)

    def test_challenges_removed_from_menus(self):
        self.assertNotIn(f'href="{reverse("accounts:challenges_home")}"', self.content)

    def test_web_bottom_bar(self):
        bar = _region(self.content, 'id="mobileBottomNav"', '</nav>')
        labels = [part.split('</span>')[0] for part in bar.split('<span>')[1:]]
        self.assertEqual(labels, ['Today', 'Meetings', 'Library', 'Community', 'Me'])
        self.assertIn(f'href="{reverse("resources:list")}"', bar)
        self.assertNotIn('Anchor', bar)

    def test_native_tabs(self):
        tabs = _region(self.content, 'id="nativeBottomTabs"', '</nav>')
        import re
        self.assertEqual(re.findall(r'data-tab="([a-z]+)"', tabs),
                         ['today', 'meetings', 'library', 'community', 'profile'])
        # The unread badge moved from the old Alerts tab onto Profile.
        profile_tab = tabs[tabs.index('data-tab="profile"'):]
        self.assertIn('id="nativeTabNotifBadge"', profile_tab)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class SimplifiedNavLoggedOutTest(TestCase):

    def test_logged_out_nav_leads_with_meetings_and_tools(self):
        content = self.client.get(reverse('core:sobriety_calculator')).content.decode()
        top = _region(content, 'id="navLinks"', '</ul>\n            </div>')
        self.assertIn('>Meetings<', top)
        self.assertIn('Tools', top)
        self.assertIn(f'href="{reverse("core:sobriety_medallion_maker")}"', top)
        self.assertNotIn('>Shop<', top)
        bar = _region(content, 'id="mobileBottomNav"', '</nav>')
        self.assertIn('<span>Meetings</span>', bar)
        self.assertNotIn('Circle', bar)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class FreeMessagingUnlimitedTest(TestCase):
    """Free users are not capped on direct messages (free tier = unlimited
    social; a tiny network can't afford friction on its one social action)."""

    def test_free_user_can_send_more_than_ten_messages(self):
        from apps.accounts.models import SupportMessage
        sender = User.objects.create_user(username='dm_a', email='a@example.com', password='pw')
        User.objects.create_user(username='dm_b', email='b@example.com', password='pw')
        sender.subscription.tier = 'free'
        sender.subscription.status = 'active'
        sender.subscription.save()
        self.client.login(username='dm_a', password='pw')
        url = reverse('accounts:send_message', args=['dm_b'])
        for i in range(12):
            self.client.post(url, {'subject': f's{i}', 'message': f'hello {i}'})
        self.assertEqual(SupportMessage.objects.filter(sender=sender).count(), 12)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class LibraryToolsNavTest(TestCase):
    """The library features (programs/classes, audio, reflections, worksheets)
    and the Premium tools are reachable from every nav surface and the hub."""

    LIBRARY = ['resources:programs', 'resources:audio', 'resources:reflections',
               'resources:worksheets']
    PREMIUM = ['accounts:recovery_coach', 'resources:workbook',
               'resources:my_worksheets', 'resources:reflection_favorites']

    def setUp(self):
        self.user = User.objects.create_user(
            username='lib_nav', email='lib@example.com', password='pw')
        self.client.login(username='lib_nav', password='pw')
        self.content = self.client.get(reverse('accounts:progress')).content.decode()

    def test_tools_dropdown_has_library_and_premium_groups(self):
        top = _region(self.content, 'id="navLinks"', '</ul>\n            </div>')
        self.assertIn('Premium Tools', top)
        for name in self.LIBRARY + self.PREMIUM:
            self.assertIn(f'href="{reverse(name)}"', top, name)
        self.assertIn(f'href="{reverse("accounts:pricing")}"', top)

    def test_mobile_menu_has_library_and_premium_sections(self):
        menu = _region(self.content, 'id="mobileSlideMenu"', 'mobile-menu-footer')
        self.assertIn('Premium Tools', menu)
        for name in self.LIBRARY + self.PREMIUM:
            self.assertIn(f'href="{reverse(name)}"', menu, name)

    def test_user_dropdown_has_premium_section(self):
        dropdown = _region(self.content, 'id="userDropdown"', 'notification-dropdown')
        self.assertIn('Premium Tools', dropdown)
        self.assertIn(f'href="{reverse("resources:workbook")}"', dropdown)

    def test_hub_lists_toolkit_premium_tools_and_every_program(self):
        from resources.programs import PROGRAMS
        resp = self.client.get(reverse('resources:list'))
        self.assertContains(resp, 'id="premium-tools"')
        for program in PROGRAMS:
            self.assertContains(resp, reverse('resources:program_detail', args=[program.slug]))


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class CommunityLabelsTest(TestCase):
    """"Community" always means the social feed. The member directory
    (accounts:community) is labelled "Members" ("Members & Groups" while
    SHOW_GROUPS_CHALLENGES_SPONSORS is on) so the two never share a name."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='labels', email='labels@example.com', password='pw')
        self.client.login(username='labels', password='pw')
        self.content = self.client.get(reverse('accounts:progress')).content.decode()

    def test_directory_links_are_labelled_members(self):
        directory = f'href="{reverse("accounts:community")}"'
        for region in (_region(self.content, 'id="userDropdown"', 'notification-dropdown'),
                       _region(self.content, 'id="mobileSlideMenu"', 'mobile-menu-footer')):
            link = region[region.index(directory):]
            link = link[:link.index('</a>')]
            self.assertIn('Members', link)
            self.assertNotIn('Groups', link)
            self.assertNotIn('> Community', link)

    def test_top_nav_community_is_the_feed(self):
        top = _region(self.content, 'id="navLinks"', '</ul>\n            </div>')
        self.assertIn(f'href="{reverse("accounts:social_feed")}"', top)
        self.assertNotIn(f'href="{reverse("accounts:community")}"', top)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class CourtLoggerReturnVisitTest(TestCase):
    """A free member who has logged a court meeting is sent back to their own
    log (nav) and sees their week on the progress home."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='court_logger', email='logger@example.com', password='pw'
        )
        self.client.login(username='court_logger', password='pw')

    def _log_meeting(self):
        from django.utils import timezone
        from apps.accounts.court_models import MeetingAttendance
        MeetingAttendance.objects.create(
            user=self.user, meeting_name='Tuesday Night Group',
            meeting_date=timezone.now(),
        )

    def test_nav_links_to_dashboard_after_first_logged_meeting(self):
        self._log_meeting()
        content = self.client.get(reverse('accounts:social_feed')).content.decode('utf-8')
        cta_idx = content.find('court-cta')
        self.assertIn('/accounts/court/', content[max(0, cta_idx - 200):cta_idx + 400])

    def test_progress_home_shows_court_card_after_logged_meeting(self):
        self._log_meeting()
        resp = self.client.get(reverse('accounts:progress'))
        self.assertContains(resp, 'id="courtCard"')
        self.assertContains(resp, '1 of 3 meetings logged this week')

    def test_progress_home_has_no_court_card_without_court_activity(self):
        resp = self.client.get(reverse('accounts:progress'))
        self.assertNotContains(resp, 'id="courtCard"')


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class AnchorIsAFreeToolTest(TestCase):
    """Free members get three Anchor messages a day, so every nav surface
    lists it with the free tools; Premium adds more messages."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='anchor_nav', email='anchor_nav@example.com', password='pw')
        self.client.login(username='anchor_nav', password='pw')
        self.content = self.client.get(reverse('accounts:progress')).content.decode()
        self.coach = f'href="{reverse("accounts:recovery_coach")}"'

    def free_part(self, region):
        return region[region.index('Free Tools'):]

    def premium_part(self, region):
        return region[region.index('Premium Tools'):region.index('Free Tools')]

    def test_tools_dropdown(self):
        top = _region(self.content, 'id="navLinks"', '</ul>\n            </div>')
        self.assertIn(self.coach, self.free_part(top))
        self.assertIn('Anchor (free to try)', self.free_part(top))
        self.assertIn('Anchor, 20 messages a day', self.premium_part(top))

    def test_mobile_menu(self):
        menu = _region(self.content, 'id="mobileSlideMenu"', 'mobile-menu-footer')
        self.assertIn(self.coach, self.free_part(menu))
        self.assertIn('Anchor, 20 messages a day', self.premium_part(menu))

    def test_account_dropdown_premium_section_says_what_premium_adds(self):
        dropdown = _region(self.content, 'id="userDropdown"', 'notification-dropdown')
        self.assertIn('Anchor, 20 messages a day', dropdown)
        self.assertNotIn('Anchor AI Coach', dropdown)

    def test_library_hub_lists_anchor_with_the_free_toolkit(self):
        html = self.client.get(reverse('resources:list')).content.decode()
        toolkit = html[:html.index('id="premium-tools"')]
        self.assertIn('3 free messages a day', toolkit)
        self.assertIn(self.coach, toolkit)

    def test_signed_out_dropdown_lists_anchor_with_the_free_tools(self):
        self.client.logout()
        html = self.client.get(reverse('core:crisis')).content.decode()
        top = _region(html, 'id="navLinks"', '</ul>\n            </div>')
        self.assertIn(f'href="{reverse("core:ai_recovery_coach")}"', self.free_part(top))

    def test_own_profile_links_to_notifications(self):
        html = self.client.get(reverse('accounts:profile', args=[self.user.username])).content.decode()
        actions = html[html.index('class="profile-actions"'):]
        self.assertIn(f'href="{reverse("accounts:notifications")}"', actions[:900])

    def test_no_prices_in_any_nav_surface(self):
        for marker, end in (('id="navLinks"', '</ul>\n            </div>'),
                            ('id="mobileSlideMenu"', 'mobile-menu-footer'),
                            ('id="mobileBottomNav"', '</nav>'), ('id="nativeBottomTabs"', '</nav>')):
            self.assertNotIn('$', _region(self.content, marker, end), marker)
