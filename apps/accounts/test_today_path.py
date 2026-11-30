"""Today as a path: counter, court card, pledge (then today's reading),
check-in (then one suggested action)."""
from datetime import timedelta

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.payment_models import Subscription


def order(html, *markers):
    return [html.index(marker) for marker in markers]


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class TodayOrderTest(TestCase):
    def member(self, username, days_sober=None, **fields):
        user = User.objects.create_user(username, f'{username.lower()}@example.com', 'pw', **fields)
        if days_sober is not None:
            user.sobriety_date = timezone.localdate() - timedelta(days=days_sober)
            user.save(update_fields=['sobriety_date'])
        return user

    def today(self, user):
        self.client.force_login(user)
        return self.client.get(reverse('accounts:progress')).content.decode()

    def test_counter_then_court_then_pledge_then_checkin(self):
        user = self.member('Anchored5512', days_sober=20)
        Subscription.objects.filter(user=user).update(tier='court', status='active')
        html = self.today(user)
        positions = order(html, 'class="counter-strip"', 'id="courtCard"', 'id="pledgeCard"', 'id="checkinFormCard"')
        self.assertEqual(positions, sorted(positions))

    def test_counter_strip_says_the_day_and_the_next_milestone(self):
        html = self.today(self.member('Steady7730', days_sober=45))
        strip = html[html.index('class="counter-strip"'):html.index('id="pledgeCard"')]
        self.assertIn('Day 45', strip)
        self.assertIn('15 days to 60 days', strip)
        self.assertIn(reverse('accounts:milestone_badge_creator'), strip)

    def test_someone_starting_today_sees_day_0_not_an_empty_space(self):
        html = self.today(self.member('OneDay1003', days_sober=0))
        self.assertIn('class="counter-strip"', html)
        self.assertIn('Day 0', html)

    def test_tabs_and_quote_card_are_gone_from_today(self):
        html = self.today(self.member('Steady7730', days_sober=45))
        self.assertNotIn('landing-tabs', html)
        self.assertNotIn('daily-thought-panel', html)

    def test_member_without_a_date_sees_the_prompt_not_the_strip(self):
        html = self.today(self.member('Friend4821'))
        self.assertNotIn('class="counter-strip"', html)
        self.assertIn('When did your recovery start?', html)

    def test_a_milestone_day_keeps_the_full_celebration_card(self):
        html = self.today(self.member('Brave1001', days_sober=30))
        self.assertIn('milestone-celebration', html)
        self.assertNotIn('class="counter-strip"', html)
        self.assertLess(html.index('milestone-celebration'), html.index('id="pledgeCard"'))


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class PledgeRevealsReadingTest(TestCase):
    def setUp(self):
        from resources.reflections import todays_reflection
        self.reflection = todays_reflection()
        self.user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        self.client.force_login(self.user)

    def reading_block(self):
        html = self.client.get(reverse('accounts:progress')).content.decode()
        start = html.index('id="todaysReading"')
        return html[html.rindex('<', 0, start):html.index('id="pledgeActions"')]

    def test_reading_is_hidden_until_the_pledge(self):
        block = self.reading_block()
        self.assertIn('hidden', block[:block.index('>')])
        self.assertIn(self.reflection.title, block)

    def test_reading_shows_after_the_pledge_and_sits_inside_the_pledge_card(self):
        self.client.post(reverse('accounts:pledge_today'))
        html = self.client.get(reverse('accounts:progress')).content.decode()
        block = self.reading_block()
        self.assertNotIn('hidden', block[:block.index('>')])
        self.assertIn("Today's reading", block)
        self.assertIn(reverse('resources:reflection_detail', args=[self.reflection.slug]), block)
        self.assertLess(html.index('id="pledgeDone"'), html.index('id="todaysReading"'))
        self.assertLess(html.index('id="todaysReading"'), html.index('id="checkinFormCard"'))

    def test_no_lock_or_premium_label_on_todays_reading(self):
        block = self.reading_block()
        self.assertNotIn('Premium', block)
        self.assertNotIn('🔒', block)

    def test_pledge_response_carries_the_reading(self):
        data = self.client.post(reverse('accounts:pledge_today')).json()
        self.assertEqual(data['reading']['url'],
                         reverse('resources:reflection_detail', args=[self.reflection.slug]))
        self.assertEqual(data['reading']['title'], self.reflection.title)

    def test_excerpt_is_short_and_ends_on_a_word(self):
        from apps.accounts.today import todays_reading
        excerpt = todays_reading()['excerpt']
        self.assertLessEqual(len(excerpt), 141)
        self.assertTrue(self.reflection.preview.startswith(excerpt.rstrip('…').rstrip()))
