"""Meetings hub (/support/meetings/) page fixes (2026-12-05).

The hub linked only state pages (collapsed, by two-letter code), so every
city page sat three clicks from the homepage. It now links the biggest city
pages directly, names states in full, and has a FAQ whose markup mirrors the
visible FAQ.
"""
import html as htmllib
import json
import re

from django.test import TestCase, override_settings
from django.urls import reverse

from apps.support_services.models import Meeting
from apps.support_services.views import POPULAR_CITY_COUNT


def _meetings(city, state, n, program='AA'):
    for i in range(n):
        Meeting.objects.create(
            name=f'{city} group {i}', slug=f'{city}-{state}-{program}-{i}'.lower().replace(' ', '-'),
            city=city, state=state, program=program,
            is_active=True, is_approved=True, attendance_option='in_person')


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class MeetingHubTests(TestCase):
    def setUp(self):
        _meetings('Chula Vista', 'CA', 5)
        _meetings('Phoenix', 'AZ', 4)
        _meetings('Tinytown', 'AZ', 2)          # below the hub threshold
        _meetings('Denver', 'CO', 6, program='NA')  # NA has its own hubs

    def get(self, query=''):
        return self.client.get(reverse('support_services:meeting_list') + query).content.decode()

    def test_title_and_h1(self):
        html = self.get()
        self.assertIn('<title>AA Meeting Finder: Local &amp; Online AA Meetings Near You', html)
        self.assertIn('>AA Meeting Finder</h1>', html)

    def test_popular_cities_link_city_hubs(self):
        html = self.get()
        self.assertIn('href="/support/meetings/ca/chula-vista/">AA meetings in Chula Vista, CA</a>', html)
        self.assertIn('href="/support/meetings/az/phoenix/">AA meetings in Phoenix, AZ</a>', html)
        self.assertNotIn('Tinytown', html.split('Popular cities')[1].split('</section>')[0])
        self.assertNotIn('AA meetings in Denver', html)
        self.assertEqual(POPULAR_CITY_COUNT, 12)

    def test_states_visible_with_full_names(self):
        html = self.get()
        self.assertNotIn('<details class="state-browse">', html)
        self.assertIn('href="/support/meetings/ca/">California (5)</a>', html)
        self.assertIn('href="/support/meetings/az/">Arizona (4)</a>', html)

    def test_faq_schema_matches_visible_faq(self):
        html = self.get()
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        faq = next(json.loads(b) for b in blocks if '"FAQPage"' in b)
        schema = [(q['name'], q['acceptedAnswer']['text']) for q in faq['mainEntity']]
        clean = lambda t: htmllib.unescape(re.sub(r'<[^>]+>', '', t)).strip()
        visible = [(clean(q), clean(a)) for q, a in re.findall(
            r'<details>\s*<summary>(.*?)</summary>\s*<p>(.*?)</p>', html, re.S)]
        self.assertEqual(len(schema), 5)
        # Questions are plain text: an HTML entity in one would show as raw code.
        self.assertNotIn('&amp;rsquo;', html)
        self.assertEqual(schema, visible)

    def test_faq_and_markup_hidden_on_search_results(self):
        html = self.get('?q=phoenix')
        self.assertNotIn('"FAQPage"', html)
        self.assertNotIn('Frequently asked questions', html)
