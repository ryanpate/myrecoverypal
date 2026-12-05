"""AA attendance sheet page accuracy (2026-12-05).

Targets "aa attendance sheet for court pdf" (Search Console: 24 impressions,
position 8.5, no clicks). Copy must match the code: logging is uncapped, the
evening reminder needs a weekly requirement, prices come from the plan rows,
and the FAQ markup is built from the same list as the visible FAQ.
"""
import html as htmllib
import json
import re

from django.template.loader import render_to_string
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.payment_models import SubscriptionPlan


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class AttendanceSheetPageTests(TestCase):
    def get(self):
        return self.client.get(reverse('core:court_attendance_sheet')).content.decode()

    def test_title_and_h1_lead_with_the_search(self):
        html = self.get()
        self.assertIn('<title>AA Attendance Sheet for Court: Free Printable PDF', html)
        self.assertIn('<h1>Free AA Attendance Sheet for Court (Printable PDF)</h1>', html)

    def test_pricing_section_uses_plan_and_report_prices(self):
        SubscriptionPlan.objects.update_or_create(
            tier='court', billing_period='monthly',
            defaults={'name': 'Court monthly', 'price': '29.99', 'is_active': True})
        html = self.get()
        self.assertIn('What does it cost?', html)
        self.assertIn('$9.99 per report', html)
        self.assertIn('$29.99 a month', html)

    def test_no_overclaims(self):
        html = self.get()
        for claim in ('Many courts', 'about 20 seconds', 'Most groups'):
            with self.subTest(claim=claim):
                self.assertNotIn(claim, html)
        self.assertIn('once you enter your weekly requirement', html)

    def test_pdf_template_makes_no_legal_claim(self):
        pdf_html = render_to_string('core/court_attendance_sheet_pdf.html', {'rows': range(15)})
        self.assertNotIn('Courts cannot require', pdf_html)
        self.assertIn('Check your court order', pdf_html)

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
