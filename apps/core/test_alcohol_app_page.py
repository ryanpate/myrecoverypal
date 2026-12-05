"""Alcohol recovery app page, second pass (2026-12-05).

Search Console shows the page for "sobriety calculator app" (51 impressions,
position 30.5) far more than "alcohol recovery app" (4, position 87.8), so
the title and H1 now lead with it. Copy must match the code: the AI coach has
a free tier, Recovery Pals are requested, not matched, and profiles are
private by default.
"""
import html as htmllib
import json
import re

from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import User


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class AlcoholAppPageTests(TestCase):
    def setUp(self):
        self.html = self.client.get(reverse('core:alcohol_recovery_app')).content.decode()

    def test_title_and_h1(self):
        self.assertIn('<title>Sobriety Calculator App for Alcohol Recovery: Free on iPhone & Web</title>',
                      self.html)
        self.assertIn('<h1>A Free Sobriety Calculator App for Alcohol Recovery</h1>', self.html)

    def test_claims_match_the_code(self):
        for wrong in ('Get matched', 'Recovery Pal Matching', 'Built by people in recovery',
                      'floods the brain', 'Takes 30 seconds', 'Be one of the first',
                      'and the AI Recovery Coach', 'unlocks advanced analytics'):
            with self.subTest(wrong=wrong):
                self.assertNotIn(wrong, self.html)
        self.assertIn('3 AI coach messages a day', self.html)
        self.assertIn('$59.99 a year, with a 7-day free trial', self.html)
        self.assertFalse(User._meta.get_field('is_profile_public').default)

    def test_links_app_calculator_and_coach(self):
        for name in ('core:get_app', 'core:sobriety_calculator', 'core:ai_recovery_coach',
                     'core:craving_sos', 'accounts:pricing'):
            with self.subTest(page=name):
                self.assertIn(f'href="{reverse(name)}"', self.html)

    def test_faq_schema_matches_visible_faq_answers(self):
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', self.html, re.S)
        faq = next(json.loads(b) for b in blocks if '"FAQPage"' in b)
        schema = [(q['name'], q['acceptedAnswer']['text']) for q in faq['mainEntity']]
        section = self.html.split('<section class="faq-section">', 1)[1].split('</section>', 1)[0]
        clean = lambda t: htmllib.unescape(re.sub(r'<[^>]+>', '', t)).strip()
        visible = [(clean(q), clean(a)) for q, a in re.findall(
            r'<h3>(.*?)</h3>\s*<p>(.*?)</p>', section, re.S)]
        self.assertEqual(len(schema), 5)
        self.assertEqual(schema, visible)
