"""Prove-attendance-to-probation-officer page accuracy (2026-12-05).

Search Console names too few searches to retitle, so this is an accuracy
pass: verification needs the fingerprint in the link (/verify/court/ alone
is a 404), monthly auto-send is Court-plan only, and the FAQ markup mirrors
the visible FAQ.
"""
import html as htmllib
import json
import re

from django.test import TestCase, override_settings
from django.urls import NoReverseMatch, reverse

from apps.accounts.payment_models import SubscriptionPlan


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class ProbationProofPageTests(TestCase):
    def get(self):
        return self.client.get(reverse('core:probation_proof_guide')).content.decode()

    def test_does_not_send_officers_to_the_bare_verify_url(self):
        with self.assertRaises(NoReverseMatch):
            reverse('verify_court_report', args=[''])
        html = self.get()
        self.assertNotIn('check at myrecoverypal.com/verify/court/;', html)
        self.assertIn('followed by the first characters of the report', html)

    def test_auto_send_is_labelled_court_plan(self):
        self.assertIn('on the Court Compliance plan it can also be sent automatically each month',
                      self.get())

    def test_court_plan_price_shown(self):
        SubscriptionPlan.objects.update_or_create(
            tier='court', billing_period='monthly',
            defaults={'name': 'Court monthly', 'price': '29.99', 'is_active': True})
        self.assertIn('at $29.99 a month for unlimited reports', self.get())

    def test_no_overclaims(self):
        html = self.get()
        for claim in ('Many courts', 'Many probation officers', 'about 20 seconds',
                      'LifeRing and other secular meetings', 'gets each one confirmed by the chair'):
            with self.subTest(claim=claim):
                self.assertNotIn(claim, html)

    def test_faq_schema_matches_visible_faq(self):
        html = self.get()
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        faq = next(json.loads(b) for b in blocks if '"FAQPage"' in b)
        schema = [(q['name'], q['acceptedAnswer']['text']) for q in faq['mainEntity']]
        clean = lambda t: htmllib.unescape(re.sub(r'<[^>]+>', '', t)).strip()
        visible = [(clean(q), clean(a)) for q, a in re.findall(
            r'<details>\s*<summary>(.*?)</summary>\s*<p>(.*?)</p>', html, re.S)]
        self.assertEqual(len(schema), 6)
        self.assertEqual(schema, visible)

    def test_competitor_table_says_when_it_was_checked(self):
        """Re-checked against each source on 2026-12-05 (12 Step Online from
        an archived copy; its site was returning errors that day)."""
        html = self.get()
        self.assertIn('checked December 5, 2026', html)
        self.assertNotIn('checked November 2026', html)
        self.assertIn('from an hour before the meeting until six hours after it starts', html)

