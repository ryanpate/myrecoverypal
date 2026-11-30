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

    def test_tabs_are_gone_and_the_quote_card_sits_below_the_path(self):
        """The quote card is only shown on Today (the feed leaves it to Today),
        so it stays, under the pledge and the check-in."""
        from apps.accounts.models import DailyRecoveryThought
        DailyRecoveryThought.objects.create(quote='Easy does it.', date=timezone.localdate())
        html = self.today(self.member('Steady7730', days_sober=45))
        self.assertNotIn('landing-tabs', html)
        self.assertLess(html.index('id="nextAction"'), html.index('class="daily-thought-panel"'))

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


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class NextActionTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        self.today = timezone.localdate()

    def checkin(self, mood=4, craving=0, user=None):
        from apps.accounts.models import DailyCheckIn
        return DailyCheckIn.objects.create(user=user or self.user, date=self.today, mood=mood,
                                           craving_level=craving, energy_level=3)

    def action(self, checkin=None):
        from apps.accounts.today import next_action
        return next_action(self.user, checkin or self.checkin())

    def test_a_hard_day_gets_support_first_even_for_a_court_member(self):
        Subscription.objects.filter(user=self.user).update(tier='court', status='active')
        action = self.action(self.checkin(mood=1, craving=4))
        self.assertEqual(action['kind'], 'support')
        self.assertEqual(action['url'], reverse('accounts:coach_start_from_checkin',
                                                args=[self.user.daily_checkins.get().id]))

    def test_court_member_behind_on_meetings_is_asked_to_log_one(self):
        Subscription.objects.filter(user=self.user).update(tier='court', status='active')
        self.user = User.objects.get(pk=self.user.pk)   # drop the cached free subscription
        action = self.action()
        self.assertEqual((action['kind'], action['title'], action['cta']),
                         ('court', '0 of 3 meetings logged this week', 'Log a meeting'))
        self.assertEqual(action['url'], reverse('accounts:court_attendance_create'))

    def test_enrolled_member_gets_todays_lesson(self):
        from resources.models import ProgramEnrollment
        ProgramEnrollment.objects.create(user=self.user, program_slug='first-30-days')
        action = self.action()
        self.assertEqual(action['kind'], 'lesson')
        self.assertTrue(action['title'].startswith('Day 1: '))
        self.assertEqual(action['url'], reverse('resources:program_day', args=['first-30-days', 1]))

    def test_new_member_with_nothing_else_is_offered_first_30_days(self):
        action = self.action()
        self.assertEqual((action['kind'], action['title']), ('lesson', 'First 30 Days: start Day 1'))
        self.assertEqual(action['url'], reverse('resources:program_detail', args=['first-30-days']))

    def test_a_lesson_already_done_today_falls_through_to_the_journal(self):
        from resources.models import ProgramDayCompletion, ProgramEnrollment
        enrollment = ProgramEnrollment.objects.create(user=self.user, program_slug='first-30-days')
        ProgramDayCompletion.objects.create(enrollment=enrollment, day=1, completed_on=self.today)
        self.assertEqual(self.action()['kind'], 'journal')

    def test_long_term_member_gets_the_journal(self):
        self.user.sobriety_date = self.today - timedelta(days=400)
        self.user.save()
        action = self.action()
        self.assertEqual((action['kind'], action['url']), ('journal', reverse('journal:create_entry')))

    def test_every_action_has_all_five_fields(self):
        for value in self.action().values():
            self.assertIsInstance(value, str)
        self.assertEqual(sorted(self.action(self.user.daily_checkins.first())), ['body', 'cta', 'kind', 'title', 'url'])

    def test_quick_checkin_returns_the_action_and_today_shows_it_on_reload(self):
        self.client.force_login(self.user)
        data = self.client.post(reverse('accounts:quick_checkin'), {'mood': 4, 'craving_level': 0}).json()
        self.assertEqual(data['next_action']['kind'], 'lesson')
        html = self.client.get(reverse('accounts:progress')).content.decode()
        block = html[html.index('id="nextAction"'):]
        self.assertIn('First 30 Days: start Day 1', block[:1200])

    def test_no_action_block_content_before_a_checkin(self):
        self.client.force_login(self.user)
        html = self.client.get(reverse('accounts:progress')).content.decode()
        start = html.index('id="nextAction"')
        self.assertIn('hidden', html[html.rindex('<', 0, start):html.index('>', start)])
