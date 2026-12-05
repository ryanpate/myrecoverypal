"""Sobriety calculator page after the Dec 2026 trim.

Search Console showed the page slipping from position 8 to 11 with a 0.4%
click rate. The copy was trimmed from ~2,400 words of search-variant FAQ
entries to the parts a visitor uses, and claims that couldn't be sourced
(a "2020 study", a lung-cancer figure from smoking research) were removed.
"""
import json
import re

from django.test import TestCase, override_settings
from django.urls import reverse


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class SobrietyCalculatorPageTests(TestCase):
    def setUp(self):
        self.html = self.client.get(reverse('core:sobriety_calculator')).content.decode()

    def test_title_and_h1_lead_with_what_sets_it_apart(self):
        self.assertIn('<title>Sobriety Calculator: Days Sober, Money Saved & Next Milestone</title>', self.html)
        self.assertIn('<h1>How Long Have You Been Sober? Days, Money Saved &amp; Next Milestone</h1>', self.html)

    def test_faq_schema_matches_visible_faq(self):
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', self.html, re.S)
        faq = next(json.loads(b) for b in blocks if '"FAQPage"' in b)
        schema_qs = [q['name'] for q in faq['mainEntity']]
        section = self.html.split('<section class="faq-section">', 1)[1].split('</section>', 1)[0]
        visible_qs = [re.sub(r'<.*?>', '', q).replace('&#x27;', "'").replace('&#39;', "'")
                      for q in re.findall(r'<h3>(.*?)</h3>', section)]
        self.assertEqual(schema_qs, visible_qs)

    def test_unsourced_claims_are_gone(self):
        for claim in ('2020 study', 'lung cancer', '16 months', 'Grapevine'):
            with self.subTest(claim=claim):
                self.assertNotIn(claim, self.html)

    def test_year_month_example_is_right(self):
        self.assertIn('500 days sober is 1 year and 4 months', self.html)
