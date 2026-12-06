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
from apps.support_services.views import POPULAR_CITY_COUNT, SEARCHED_CITIES, popular_cities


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


class SearchedCitiesTests(TestCase):
    """Second pass (2026-12-05): the hub also links the city pages that get
    the most search impressions, which were not among the 12 biggest."""

    def setUp(self):
        for i in range(POPULAR_CITY_COUNT):          # twelve big cities
            _meetings(f'Bigcity{i}', 'NY', 10)
        _meetings('Chula Vista', 'CA', 4)            # searched-for, a hub
        _meetings('Costa Mesa', 'CA', 2)             # searched-for, below the hub threshold
        _meetings('Smallville', 'CA', 5)             # a hub, but not searched-for

    def test_searched_city_is_added_after_the_biggest(self):
        from apps.support_services.hubs import hub_cities
        cities = popular_cities(hub_cities())
        names = [c['city'] for c in cities]
        self.assertEqual(len(cities), POPULAR_CITY_COUNT + 1)
        self.assertEqual(names[-1], 'Chula Vista')
        self.assertNotIn('Costa Mesa', names)
        self.assertNotIn('Smallville', names)

    def test_no_duplicates_when_a_searched_city_is_already_big(self):
        from apps.support_services.hubs import hub_cities
        _meetings('Laredo', 'TX', 50)                # now the biggest city, and searched-for
        cities = popular_cities(hub_cities())
        keys = [(c['state'], c['slug']) for c in cities]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(keys[0], ('TX', 'laredo'))

    def test_list_is_short_and_well_formed(self):
        self.assertLessEqual(len(SEARCHED_CITIES), 10)
        for state, slug in SEARCHED_CITIES:
            self.assertRegex(state, r'^[A-Z]{2}$')
            self.assertRegex(slug, r'^[a-z0-9-]+$')

    @override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
    def test_hub_page_links_the_searched_city(self):
        html = self.client.get(reverse('support_services:meeting_list')).content.decode()
        self.assertIn('href="/support/meetings/ca/chula-vista/">AA meetings in Chula Vista, CA</a>', html)

