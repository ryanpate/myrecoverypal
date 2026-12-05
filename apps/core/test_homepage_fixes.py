"""Homepage fixes (2026-12-05).

The page carried FAQPage markup with no visible FAQ, and that markup
advertised features that are switched off (groups, challenges, sponsors,
anonymous posting) and a "24/7" coach. The H1 never said "sobriety tracker",
the homepage's biggest search, and the highest-traffic tools had no link.
"""
import html as htmllib
import json
import re

from django.test import TestCase, override_settings
from django.urls import reverse


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class HomepageFixTests(TestCase):
    def setUp(self):
        self.html = self.client.get(reverse('core:index')).content.decode()

    def test_title_and_h1_say_sobriety_tracker(self):
        self.assertIn('<title>MyRecoveryPal: Free Sobriety Tracker & Recovery Community</title>', self.html)
        self.assertIn('<h1 class="ml-h1">A free sobriety tracker that shows your next medallion</h1>',
                      self.html)

    def test_faq_is_visible_and_schema_matches_it(self):
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', self.html, re.S)
        faq = next(json.loads(b) for b in blocks if '"FAQPage"' in b)
        schema = [(q['name'], q['acceptedAnswer']['text']) for q in faq['mainEntity']]
        clean = lambda t: htmllib.unescape(re.sub(r'<[^>]+>', '', t)).strip()
        visible = [(clean(q), clean(a)) for q, a in re.findall(
            r'<details>\s*<summary>(.*?)</summary>\s*<p>(.*?)</p>', self.html, re.S)]
        self.assertEqual(len(schema), 6)
        self.assertEqual(schema, visible)

    def test_no_switched_off_features_or_unsourced_claims(self):
        for claim in ('24/7', 'anonymous posting', 'support groups', 'sponsors',
                      'recovery challenges', 'evidence-based', 'informed by CBT'):
            with self.subTest(claim=claim):
                self.assertNotIn(claim, self.html)

    def test_links_the_highest_traffic_pages(self):
        for name in ('sobriety_calculator', 'clean_time_calculator', 'relapse_prevention_plan',
                     'alcohol_recovery_app', 'drug_addiction_recovery_app', 'sober_grid_alternative'):
            with self.subTest(page=name):
                self.assertIn(f'href="{reverse("core:" + name)}" data-promo="landing_tools_', self.html)

    def test_faq_has_no_prices(self):
        """Prices live in the plan cards, which hide them where they can't be shown."""
        section = self.html.split('id="ml-faq"', 1)[1].split('</section>', 1)[0]
        self.assertNotIn('$', section)
