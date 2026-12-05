"""Sober Grid alternative page, Dec 2026.

The page said Beau Mann 'passed away in October 2021 at age 38' and that
Sober Grid shut down because of it. Public reporting (Wikipedia, AP) has him
missing from November 2021 and his remains found in May 2023; no source ties
the shutdown to his death. It also advertised groups, challenges and
anonymous posting, which SHOW_GROUPS_CHALLENGES_SPONSORS has hidden since
Oct 2026.
"""
import json
import re

from django.test import TestCase, override_settings
from django.urls import reverse


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class SoberGridPageTests(TestCase):
    def setUp(self):
        self.html = self.client.get(reverse('core:sober_grid_alternative')).content.decode()

    def test_founder_facts_match_public_reporting(self):
        for wrong in ('October 2021', 'age 38', 'following the tragic passing',
                      'shut down after its founder'):
            with self.subTest(wrong=wrong):
                self.assertNotIn(wrong, self.html)
        self.assertIn('went missing', self.html)
        self.assertIn('November 2023', self.html)

    def test_no_hidden_features_advertised(self):
        main = self.html.split('<!-- Hero Section -->', 1)[1].split('<!-- Related Recovery Tools -->', 1)[0]
        for feature in ('Recovery Groups', 'recovery groups', 'Challenges', 'challenges', 'anonymous'):
            with self.subTest(feature=feature):
                self.assertNotIn(feature, main)

    def test_faq_schema_matches_visible_faq(self):
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', self.html, re.S)
        faq = next(json.loads(b) for b in blocks if '"FAQPage"' in b)
        section = self.html.split('<section class="faq-section">', 1)[1].split('</section>', 1)[0]
        visible = [(re.sub(r'<.*?>', '', q), re.sub(r'<.*?>', '', a))
                   for q, a in re.findall(r'<h3>(.*?)</h3>\s*<p>(.*?)</p>', section, re.S)]
        self.assertEqual(
            [(q['name'], q['acceptedAnswer']['text']) for q in faq['mainEntity']], visible)

    def test_ai_coach_is_not_listed_as_premium_only(self):
        """Free members get 3 coach messages a day; Premium gets 20."""
        self.assertNotIn('Premium ($9.99/mo)</td>', self.html)
        self.assertIn('Free: 3 messages a day. Premium ($9.99/mo): 20 a day', self.html)
        self.assertIn('3 AI coach messages a day are all free', self.html)
        self.assertNotIn('Takes 30 seconds', self.html)

    @override_settings(SHOW_GROUPS_CHALLENGES_SPONSORS=False)
    def test_tools_block_card_does_not_promise_groups(self):
        html = self.client.get(reverse('core:sobriety_calculator')).content.decode()
        self.assertNotIn('recovery groups, AI coach', html)
