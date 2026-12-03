"""Years can show as a number ("5 Years") instead of a Roman numeral ("V")."""
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.milestone_image import format_sobriety_time, generate_milestone_image


class YearNumberFormatTest(TestCase):

    def test_years_num_shows_the_number_with_a_label(self):
        self.assertEqual(format_sobriety_time(5 * 365, 'years_num'), ('5', 'Years'))
        self.assertEqual(format_sobriety_time(365, 'years_num'), ('1', 'Year'))

    def test_roman_years_are_unchanged(self):
        self.assertEqual(format_sobriety_time(5 * 365, 'years'), ('V', ''))

    def test_renders_differently_from_roman(self):
        cache.clear()
        self.assertNotEqual(generate_milestone_image(1825, time_format='years'),
                            generate_milestone_image(1825, time_format='years_num'))


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class YearNumberViewTest(TestCase):

    def test_image_view_accepts_years_num(self):
        cache.clear()
        resp = self.client.get(reverse('accounts:milestone_image', args=[1825]),
                               {'style': 'classic', 'time_format': 'years_num'})
        self.assertEqual(resp.content, generate_milestone_image(
            1825, style='classic', time_format='years_num'))

    def test_creator_offers_both_year_styles(self):
        resp = self.client.get(reverse('accounts:milestone_badge_creator'))
        self.assertContains(resp, '<option value="years_num">Years (number: 5)</option>')
