"""AI recovery coach page (optimize-existing-page, 2026-12-05).

Targets "ai sobriety coach" and answers the plan and price questions AI
search keeps asking. Every claim must match the coach code and pricing page.
"""
import html as htmllib
import json
import re

from django.test import TestCase, override_settings
from django.urls import reverse


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class AICoachPageTests(TestCase):
    def setUp(self):
        self.html = self.client.get(reverse('core:ai_recovery_coach')).content.decode()

    def test_title_and_h1_carry_the_term(self):
        title = re.search(r'<title>(.*?)</title>', self.html, re.S).group(1)
        self.assertIn('AI Sobriety Coach', title)
        h1 = re.search(r'<h1[^>]*>(.*?)</h1>', self.html, re.S).group(1)
        self.assertIn('AI Sobriety Coach', h1)

    def test_prices_and_limits_match_the_product(self):
        for fact in ('$9.99', '$59.99', '3 messages a day', '20 messages a day',
                     '7-day free trial', 'Cancel anytime'):
            with self.subTest(fact=fact):
                self.assertIn(fact, self.html)

    def test_no_unbacked_or_hidden_feature_claims(self):
        for claim in ('24/7', 'Recovery groups', '$150-300', '$60-100',
                      'never shared with', 'completely private',
                      'trained in addiction', 'used by addiction counselors'):
            with self.subTest(claim=claim):
                self.assertNotIn(claim.lower(), self.html.lower())

    def test_faq_schema_matches_visible_faq(self):
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', self.html, re.S)
        faq = next(json.loads(b) for b in blocks if '"FAQPage"' in b)
        schema = [(q['name'], q['acceptedAnswer']['text']) for q in faq['mainEntity']]
        visible = [(htmllib.unescape(q).strip(), htmllib.unescape(a).strip()) for q, a in re.findall(
            r'<div class="faq-item">\s*<h3>(.*?)</h3>\s*<p>(.*?)</p>', self.html, re.S)]
        self.assertEqual(len(schema), 6)
        self.assertEqual(schema, visible)

    def test_links_to_sos_and_sponsor_guide(self):
        self.assertIn(reverse('core:craving_sos'), self.html)
        self.assertIn(reverse('resources:detail', kwargs={'slug': 'how-to-find-a-sponsor'}), self.html)
