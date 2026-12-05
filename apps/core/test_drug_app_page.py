"""Drug addiction recovery app page, second pass (2026-12-05).

Search Console: 666 impressions at position 47.6, mostly "addiction recovery
app" and "addiction app" beyond position 70, so the title stays and the copy
is fixed. It gave withdrawal timelines with no source, listed the AI coach as
Premium-only, said Recovery Pals are "matched", and said check-ins track
"triggers" (the model has mood, craving and energy).
"""
import html as htmllib
import json
import re

from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import DailyCheckIn


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class DrugAppPageTests(TestCase):
    def setUp(self):
        self.html = self.client.get(reverse('core:drug_addiction_recovery_app')).content.decode()

    def test_title_kept_and_h1(self):
        self.assertIn('<title>Free Drug Addiction Recovery App (2026): Clean Time Tracker</title>', self.html)
        self.assertIn('<h1>Free Drug Addiction Recovery App and Clean Time Tracker</h1>', self.html)

    def test_no_unsourced_withdrawal_timelines(self):
        for claim in ('peaks within 72 hours', '3 to 7 days', '1 to 2 weeks', '2 to 8 weeks',
                      'dopamine system slowly recalibrating', 'normal part of the brain healing',
                      'difference between pushing through and giving up'):
            with self.subTest(claim=claim):
                self.assertNotIn(claim, self.html)
        self.assertIn('Talk to a doctor or a treatment provider before you stop', self.html)
        self.assertIn('1-800-662-4357', self.html)

    def test_claims_match_the_code(self):
        for wrong in ('Get matched', 'Recovery Pal Matching', 'cravings, and triggers',
                      'Someone to call', 'Takes 30 seconds', 'and the AI Recovery Coach',
                      'for advanced tools'):
            with self.subTest(wrong=wrong):
                self.assertNotIn(wrong, self.html)
        fields = {f.name for f in DailyCheckIn._meta.get_fields()}
        self.assertTrue({'mood', 'craving_level', 'energy_level'} <= fields)
        self.assertIn('3 AI coach messages a day', self.html)
        self.assertIn('$59.99 a year, with a 7-day free trial', self.html)

    def test_links(self):
        for name in ('core:get_app', 'core:clean_time_calculator', 'core:ai_recovery_coach',
                     'core:craving_sos', 'accounts:pricing', 'support_services:na_home'):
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
        self.assertEqual(len(schema), 6)
        self.assertEqual(schema, visible)
