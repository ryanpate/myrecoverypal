"""Online meetings proof of attendance page accuracy (2026-12-05).

Searches: "online aa meetings proof of attendance" (pos 6.8), "do online aa
meetings count for court" (pos 4.7). Copy must match the code: the chair
link has a time window, listings show each meeting's own time zone, the
online AA count leaves NA out, and the FAQ markup mirrors the visible FAQ.
"""
import html as htmllib
import json
import re

from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.court_views import CHAIR_WINDOW_AFTER, CHAIR_WINDOW_BEFORE
from apps.accounts.payment_models import SubscriptionPlan
from apps.support_services.models import Meeting


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class OnlineProofPageTests(TestCase):
    def get(self):
        return self.client.get(reverse('core:online_meeting_proof'))

    def test_title_and_h1(self):
        html = self.get().content.decode()
        self.assertIn('<title>Online AA Meetings with Proof of Attendance for Court', html)
        self.assertIn('<h1>Online AA Meetings with Proof of Attendance for Court</h1>', html)
        self.assertIn('Do online AA meetings count for court?', html)

    def test_chair_link_window_matches_code(self):
        self.assertEqual(CHAIR_WINDOW_BEFORE.total_seconds(), 3600)
        self.assertEqual(CHAIR_WINDOW_AFTER.total_seconds(), 6 * 3600)
        self.assertIn('from an hour before the meeting until six hours after it starts',
                      self.get().content.decode())

    def test_no_overclaims(self):
        html = self.get().content.decode()
        for claim in ('Many courts', 'about 20 seconds', 'times in your time zone',
                      'every hour of the day', 'many probation officers'):
            with self.subTest(claim=claim):
                self.assertNotIn(claim, html)

    def test_pricing_section(self):
        SubscriptionPlan.objects.update_or_create(
            tier='court', billing_period='monthly',
            defaults={'name': 'Court monthly', 'price': '29.99', 'is_active': True})
        html = self.get().content.decode()
        self.assertIn('What does it cost?', html)
        self.assertIn('$9.99 per report', html)
        self.assertIn('$29.99 a month', html)

    def test_online_count_excludes_na(self):
        base = dict(is_active=True, is_approved=True, attendance_option='online')
        Meeting.objects.create(name='AA online', slug='aa-online-x', program='AA', **base)
        Meeting.objects.create(name='NA online', slug='na-online-x', program='NA', **base)
        self.assertEqual(self.get().context['online_count'], 1)

    def test_faq_schema_matches_visible_faq(self):
        html = self.get().content.decode()
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        faq = next(json.loads(b) for b in blocks if '"FAQPage"' in b)
        schema = [(q['name'], q['acceptedAnswer']['text']) for q in faq['mainEntity']]
        clean = lambda t: htmllib.unescape(re.sub(r'<[^>]+>', '', t)).strip()
        visible = [(clean(q), clean(a)) for q, a in re.findall(
            r'<details>\s*<summary>(.*?)</summary>\s*<p>(.*?)</p>', html, re.S)]
        self.assertEqual(len(schema), 7)
        self.assertEqual(schema, visible)

    def test_second_pass_wording(self):
        html = self.get().content.decode()
        self.assertIn('Are there court-approved online AA meetings or classes?', html)
        self.assertIn('AA does not approve or certify meetings for courts', html)
        self.assertIn('each AA group decides for itself whether to confirm attendance', html)
        for bad in ('<span class="omp-tag">Best</span>', '{%', '&amp;rsquo;'):
            with self.subTest(bad=bad):
                self.assertNotIn(bad, html)

