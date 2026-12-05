"""Sobriety medallion maker page accuracy (2026-12-05).

The page ranks well (1,684 impressions, 147 clicks, position 5.2), so the
title only gains "Virtual" ("virtual sobriety chip": 21 impressions, position
19.9). It said all 24 styles need no signup; only three are open without an
account. The FAQ markup had drifted from the visible FAQ.
"""
import html as htmllib
import json
import re

from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.milestone_image import BADGE_STYLES, FREE_BADGE_STYLES


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class MedallionMakerPageTests(TestCase):
    def setUp(self):
        self.html = self.client.get(reverse('core:sobriety_medallion_maker')).content.decode()

    def test_title_and_h1(self):
        self.assertIn('<title>Custom Sobriety Medallion Maker: Free Virtual AA Chips & Badges</title>',
                      self.html)
        self.assertIn('<h1>Your <span>Sobriety Medallion</span>, Made in Seconds</h1>', self.html)

    def test_style_counts_match_the_code(self):
        self.assertEqual(len(BADGE_STYLES), 24)
        self.assertEqual(FREE_BADGE_STYLES, {'classic', 'silver', 'mountain'})
        self.assertIn('3 styles free with no signup; all 24 with a free account', self.html)
        self.assertIn('Three styles (Classic, Silver and Mountain) are free', self.html)

    def test_no_overclaims(self):
        main = self.html.split('<div class="smm">', 1)[1].split('More Recovery Tools', 1)[0]
        head = self.html.split('</head>', 1)[0]
        for claim in ('10 seconds', 'no signup, no catch', 'free forever', 'No signup required',
                      'since the 1940s', 'anniversary tokens', '$10–30', 'updates itself',
                      'downloaded free forever'):
            with self.subTest(claim=claim):
                self.assertNotIn(claim, main)
                self.assertNotIn(claim, head)

    def test_faq_schema_matches_visible_faq(self):
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', self.html, re.S)
        faq = next(json.loads(b) for b in blocks if '"FAQPage"' in b)
        schema = [(q['name'], q['acceptedAnswer']['text']) for q in faq['mainEntity']]
        clean = lambda t: htmllib.unescape(re.sub(r'<[^>]+>', '', t)).strip()
        visible = [(clean(q), clean(a)) for q, a in re.findall(
            r'<details>\s*<summary>(.*?)</summary>\s*<p>(.*?)</p>', self.html, re.S)]
        self.assertEqual(len(schema), 9)
        self.assertEqual(schema, visible)
