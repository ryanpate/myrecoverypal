"""Sobriety and clean-time calculators: no medical claims (2026-12-05).

Both showed a "benefits unlocked" timeline with unsourced medical claims
("Liver fat reduces up to 15%", "Alcohol completely leaves your bloodstream"
at 3 days, "Dopamine receptors begin to recover"). The timeline now says what
people commonly report and carries a caveat. The pages also said the date
"never leaves your browser", but the milestone-email form sends it.
"""
import html as htmllib
import json
import re

from django.test import TestCase, override_settings
from django.urls import reverse

PAGES = ('core:sobriety_calculator', 'core:clean_time_calculator')

MEDICAL = ('Liver fat', 'bloodstream', 'Blood sugar', 'Stomach lining', 'blood pressure',
           'Cardiovascular', 'heart disease', 'and stroke', 'Dopamine receptors', 'cognitive recovery',
           'Most substances clear', 'Acute withdrawal begins', 'Health Benefits Unlocked',
           'Recovery Benefits Unlocked', 'health benefits', 'Health benefits')


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class CalculatorClaimsTests(TestCase):
    def get(self, name):
        return self.client.get(reverse(name)).content.decode()

    def test_no_medical_claims(self):
        for name in PAGES:
            html = self.get(name)
            for claim in MEDICAL:
                with self.subTest(page=name, claim=claim):
                    self.assertNotIn(claim, html)

    def test_timeline_has_a_caveat(self):
        for name in PAGES:
            html = self.get(name)
            with self.subTest(page=name):
                self.assertIn('What Many People Notice', html)
                self.assertIn('not a medical timeline', html)
                self.assertIn('talk to a doctor first', html)

    def test_privacy_wording_allows_for_the_email_form(self):
        for name in PAGES:
            html = self.get(name)
            with self.subTest(page=name):
                self.assertNotIn('never leaves your browser', html)
                self.assertNotIn("it isn't sent to our servers", html)
                self.assertIn(reverse('accounts:counter_email_signup'), html)
                self.assertIn('unless you ask for milestone emails or create an account', html)

    def test_faq_schema_matches_visible_faq_answers(self):
        for name in PAGES:
            html = self.get(name)
            blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
            faq = next(json.loads(b) for b in blocks if '"FAQPage"' in b)
            schema = [(q['name'], q['acceptedAnswer']['text']) for q in faq['mainEntity']]
            section = html.split('<section class="faq-section">', 1)[1].split('</section>', 1)[0]
            clean = lambda t: htmllib.unescape(re.sub(r'<[^>]+>', '', t)).strip()
            visible = [(clean(q), clean(a)) for q, a in re.findall(
                r'<h3>(.*?)</h3>\s*<p>(.*?)</p>', section, re.S)]
            with self.subTest(page=name):
                self.assertEqual(schema, visible)
