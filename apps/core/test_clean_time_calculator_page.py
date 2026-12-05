"""Clean time calculator page after the Dec 2026 trim.

'clean date calculator' (190 impressions, pos 7.9) was its biggest search and
wasn't in the title. Duplicate sections were merged, research claims with no
source removed, and the FAQ schema made to match the visible FAQ.
"""
import json
import re

from django.test import TestCase, override_settings
from django.urls import reverse


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class CleanTimeCalculatorPageTests(TestCase):
    def setUp(self):
        self.html = self.client.get(reverse('core:clean_time_calculator')).content.decode()

    def test_title_and_h1_carry_both_searches(self):
        self.assertIn('<title>Clean Date & Clean Time Calculator: Days Clean + NA Key Tags</title>', self.html)
        self.assertIn('<h1>Clean Time Calculator: Count Your Days From Your Clean Date</h1>', self.html)

    def test_faq_schema_matches_visible_faq(self):
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', self.html, re.S)
        faq = next(json.loads(b) for b in blocks if '"FAQPage"' in b)
        section = self.html.split('<section class="faq-section">', 1)[1].split('</section>', 1)[0]
        visible = [re.sub(r'<.*?>', '', q).replace('&#x27;', "'").replace('&#39;', "'")
                   for q in re.findall(r'<h3>(.*?)</h3>', section)]
        self.assertEqual([q['name'] for q in faq['mainEntity']], visible)

    def test_unsourced_research_claims_are_gone(self):
        for claim in ('National Institute on Drug Abuse', 'Research shows', 'substantially healed'):
            with self.subTest(claim=claim):
                self.assertNotIn(claim, self.html)

    def test_key_tags_listed_once_in_body(self):
        body = self.html.split('<!-- Content Section -->', 1)[1].split('<!-- FAQ Section -->', 1)[0]
        self.assertEqual(body.count('Glow-in-the-dark (1 year)'), 1)
