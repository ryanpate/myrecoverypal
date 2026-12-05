"""Alcohol and drug recovery app landing pages, Dec 2026.

Both advertised recovery groups, 30/60/90-day challenges, sponsors and
anonymous posting (group posts only), all hidden by
SHOW_GROUPS_CHALLENGES_SPONSORS since Oct 2026. They also promised a
community 'here around the clock' and cited 'research' with no source.
"""
import json
import re

from django.test import TestCase, override_settings
from django.urls import reverse

PAGES = ('core:alcohol_recovery_app', 'core:drug_addiction_recovery_app')


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class RecoveryAppPageTests(TestCase):
    def _main(self, name):
        html = self.client.get(reverse(name)).content.decode()
        start = html.index('<section class="ar-hero">')
        end = html.index('More Recovery Tools')
        return html, html[start:end]

    def test_no_hidden_features_or_unbacked_claims(self):
        for name in PAGES:
            _, main = self._main(name)
            for phrase in ('Recovery Groups', 'join groups', 'Challenges', '30/60/90', '30, 60, or 90',
                           'sponsors', 'anonymously', '24/7', 'around the clock',
                           'Research shows', 'research shows', 'Actually Works', 'community includes'):
                with self.subTest(page=name, phrase=phrase):
                    self.assertNotIn(phrase, main)

    def test_faq_schema_matches_visible_faq(self):
        for name in PAGES:
            html, _ = self._main(name)
            blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
            faq = next(json.loads(b) for b in blocks if '"FAQPage"' in b)
            section = html.split('<section class="faq-section">', 1)[1].split('</section>', 1)[0]
            visible = [re.sub(r'<.*?>', '', q).replace('&#x27;', "'").replace('&#39;', "'").strip()
                       for q in re.findall(r'<h3>(.*?)</h3>', section)]
            with self.subTest(page=name):
                self.assertEqual([q['name'] for q in faq['mainEntity']], visible)

    def test_meeting_finder_linked(self):
        _, alcohol = self._main('core:alcohol_recovery_app')
        self.assertIn(f'href="{reverse("support_services:meeting_list")}"', alcohol)
        _, drug = self._main('core:drug_addiction_recovery_app')
        self.assertIn(f'href="{reverse("support_services:na_home")}"', drug)
