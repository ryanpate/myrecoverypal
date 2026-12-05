"""Internal links from the Dec 2026 internal-linking pass, part 2.

- /drug-addiction-recovery-app/ had no body links: its only inbound links
  were on pages that now 301 elsewhere.
- Several templates linked URLs that only 301 (sobriety-counter-app,
  free-aa-app, mental-health-recovery-app). The sobriety calculator's
  "sobriety counter app" links 301'd straight back to the calculator.
- Resource guides were reachable only through category pages, 3-4 clicks
  from home, and Google left most of them "Crawled - currently not indexed".
"""
from django.test import TestCase, override_settings
from django.urls import reverse

from resources.models import Resource, ResourceCategory

REDIRECTING = ('core:sobriety_counter_app', 'core:free_aa_app',
               'core:mental_health_recovery_app')


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class OrphanAppPageTests(TestCase):
    def test_related_tools_block_links_drug_app(self):
        html = self.client.get(reverse('core:alcohol_recovery_app')).content.decode()
        self.assertIn(f'href="{reverse("core:drug_addiction_recovery_app")}"', html)

    def test_drug_app_page_does_not_link_itself_in_the_block(self):
        url = reverse('core:drug_addiction_recovery_app')
        html = self.client.get(url).content.decode()
        self.assertNotIn('Drug Addiction Recovery App</h3>', html)

    def test_sober_grid_page_links_drug_app(self):
        html = self.client.get(reverse('core:sober_grid_alternative')).content.decode()
        self.assertIn(f'href="{reverse("core:drug_addiction_recovery_app")}"', html)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class NoLinksToRedirectsTests(TestCase):
    PAGES = ('core:index', 'core:sobriety_calculator', 'core:alcohol_recovery_app',
             'core:sober_grid_alternative', 'resources:list')

    def test_no_internal_links_to_redirecting_urls(self):
        for page in self.PAGES:
            html = self.client.get(reverse(page)).content.decode()
            for name in REDIRECTING:
                with self.subTest(page=page, link=name):
                    self.assertNotIn(f'href="{reverse(name)}"', html)

    def test_those_urls_still_redirect(self):
        # Removing the links must not break old bookmarks and backlinks.
        for name in REDIRECTING:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 301)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class ResourceHubGuideListTests(TestCase):
    def setUp(self):
        cat = ResourceCategory.objects.create(name='Coping', slug='coping', description='x')
        self.live = Resource.objects.create(
            title='How to Find a Sponsor', slug='how-to-find-a-sponsor',
            category=cat, description='d')
        self.gone = Resource.objects.create(
            title='Retired Guide', slug='retired-guide',
            category=cat, description='d', is_active=False)

    def test_hub_links_every_active_guide(self):
        html = self.client.get(reverse('resources:list')).content.decode()
        self.assertIn('All Recovery Guides', html)
        self.assertIn(f'href="{self.live.get_absolute_url()}"', html)

    def test_hub_skips_inactive_guides(self):
        html = self.client.get(reverse('resources:list')).content.decode()
        self.assertNotIn(self.gone.get_absolute_url(), html)

    def test_list_hidden_on_search(self):
        html = self.client.get(reverse('resources:list') + '?q=sponsor').content.decode()
        self.assertNotIn('All Recovery Guides', html)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class RelapsePlanGuideLinksTests(TestCase):
    def test_faq_links_trigger_and_coping_guides(self):
        html = self.client.get(reverse('core:relapse_prevention_plan')).content.decode()
        self.assertIn('/resources/resource/trigger-identification-worksheet/">personal triggers</a>', html)
        self.assertIn('/resources/resource/coping-skills-for-cravings/">coping strategies</a>', html)
