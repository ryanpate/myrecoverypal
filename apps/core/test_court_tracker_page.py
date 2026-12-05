"""Court-ordered meeting tracker page accuracy (2026-12-05).

Copy must match the code: verification needs the fingerprint in the link
(/verify/court/ alone is a 404), monthly auto-send is Court-plan only, and
the FAQ markup mirrors the visible FAQ.
"""
import html as htmllib
import json
import re

from django.test import TestCase, override_settings
from django.urls import NoReverseMatch, reverse

from apps.accounts.payment_models import SubscriptionPlan


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class CourtTrackerPageTests(TestCase):
    def get(self):
        return self.client.get(reverse('core:court_ordered_meeting_tracker')).content.decode()

    def test_bare_verify_url_does_not_exist_and_page_does_not_send_people_there(self):
        with self.assertRaises(NoReverseMatch):
            reverse('verify_court_report', args=[''])
        html = self.get()
        self.assertNotIn('paste the fingerprint at', html)
        self.assertIn('followed by the first characters of the fingerprint', html)

    def test_auto_send_is_labelled_court_plan(self):
        self.assertIn('On the Court Compliance plan you can also turn on auto-send', self.get())

    def test_no_overclaims(self):
        html = self.get()
        for claim in ('Many courts', 'Increasingly', 'in ten seconds'):
            with self.subTest(claim=claim):
                self.assertNotIn(claim, html)

    def test_yearly_court_price_shown_when_plan_exists(self):
        SubscriptionPlan.objects.update_or_create(
            tier='court', billing_period='yearly',
            defaults={'name': 'Court yearly', 'price': '269.00', 'is_active': True})
        self.assertIn('or $269.00 a year', self.get())

    def test_faq_schema_matches_visible_faq(self):
        html = self.get()
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        faq = next(json.loads(b) for b in blocks if '"FAQPage"' in b)
        schema = [(q['name'], q['acceptedAnswer']['text']) for q in faq['mainEntity']]
        clean = lambda t: htmllib.unescape(re.sub(r'<[^>]+>', '', t)).strip()
        visible = [(clean(q), clean(a)) for q, a in re.findall(
            r'<details>\s*<summary>(.*?)</summary>\s*<p>(.*?)</p>', html, re.S)]
        self.assertEqual(len(schema), 7)
        self.assertEqual(schema, visible)
