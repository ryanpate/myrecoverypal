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
        self.assertIn('Next milestone: 60 days', strip)
        self.assertIn('15 to go', strip)
        self.assertIn(reverse('accounts:milestone_badge_creator'), strip)

    def strip(self, user):
        html = self.today(user)
        return html[html.index('class="counter-strip"'):html.index('id="pledgeCard"')]

    def test_someone_starting_today_sees_day_one_wording(self):
        strip = self.strip(self.member('OneDay1003', days_sober=0))
        self.assertIn('Today is day one', strip)
        self.assertNotIn('to go', strip)
        self.assertNotIn('counter-strip-bar', strip)

    def test_a_start_date_of_tomorrow_never_prints_a_negative_day(self):
        """Logging a slip for today sets the start date to tomorrow."""
        strip = self.strip(self.member('Rising1188', days_sober=-1))
        self.assertIn('Your count starts tomorrow', strip)
        self.assertNotIn('Day -', strip)
        self.assertNotIn('width: -', strip)

    def test_years_in_keeps_the_years_and_months_line(self):
        strip = self.strip(self.member('Strong1002', days_sober=400))
        self.assertIn('1 year', strip)
        self.assertIn('strong', strip)

    def test_a_milestone_day_still_offers_the_medallion(self):
        for days in (1, 14, 30):
            html = self.today(self.member(f'Member{days}', days_sober=days))
            top = html[html.index('class="today-top"'):html.index('id="pledgeCard"')]   # not the nav
            self.assertIn('milestone-celebration', top, days)
            self.assertIn(reverse('accounts:milestone_badge_creator'), top, days)

    def test_court_card_is_above_the_pledge_for_every_kind_of_court_member(self):
        from apps.accounts.court_models import MeetingAttendance
        by_interest = self.member('Hopeful2291', days_sober=20)
        by_interest.interests = ['court']
        by_interest.save()
        by_log = self.member('Brave5678', days_sober=20)
        MeetingAttendance.objects.create(user=by_log, meeting_name='Tuesday group', meeting_date=timezone.now())
        for user in (by_interest, by_log):
            html = self.today(user)
            self.assertLess(html.index('id="courtCard"'), html.index('id="pledgeCard"'), user.username)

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
        self.user = User.objects.get(pk=self.user.pk)   # drop the cached free subscription
        self.assertEqual(self.action(self.checkin())['kind'], 'court')   # a court member on an okay day
        self.user.daily_checkins.all().delete()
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

    def test_one_old_logged_meeting_does_not_make_the_court_log_the_daily_suggestion(self):
        from apps.accounts.court_models import MeetingAttendance
        MeetingAttendance.objects.create(user=self.user, meeting_name='Once',
                                         meeting_date=timezone.now() - timedelta(days=180))
        self.assertEqual(self.action()['kind'], 'lesson')

    def test_a_member_who_chose_the_court_focus_is_asked_to_log_a_meeting(self):
        self.user.interests = ['court']
        self.user.save()
        self.assertEqual(self.action()['kind'], 'court')

    def test_reloading_today_after_a_hard_checkin_shows_support_and_no_upgrade_link(self):
        self.client.force_login(self.user)
        self.checkin(mood=1, craving=4)
        html = self.client.get(reverse('accounts:progress')).content.decode()
        start = html.index('id="nextAction"')
        block = html[start:html.index('</div>', start)]
        self.assertIn('Talk it through with Anchor', block)
        self.assertNotIn(reverse('accounts:pricing'), block)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class HardMomentTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        self.client.force_login(self.user)

    def full_checkin(self, mood, craving):
        return self.client.post(reverse('accounts:daily_checkin'),
                                {'mood': mood, 'craving_level': craving, 'energy_level': 3}, follow=True)

    def test_no_premium_pitch_after_a_hard_full_checkin(self):
        response = self.full_checkin(1, 4)
        self.assertNotContains(response, 'Premium insights')

    def test_the_pitch_still_shows_after_an_okay_full_checkin(self):
        response = self.full_checkin(4, 0)
        self.assertContains(response, 'Premium insights')


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class PledgeScriptUsesTheFreshReadingTest(TestCase):
    """The reading is rendered when the page loads, which can be a different
    local day from the pledge (first visit before the time zone is saved, or a
    page left open over midnight). The pledge response carries the right one."""

    def test_script_fills_the_block_from_the_pledge_response(self):
        user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        self.client.force_login(user)
        html = self.client.get(reverse('accounts:progress')).content.decode()
        for marker in ('id="todaysReadingTitle"', 'id="todaysReadingExcerpt"', 'id="todaysReadingRead"',
                       'id="todaysReadingListen"', 'data.reading.title', 'data.reading.url',
                       'data.reading.excerpt', 'data.reading.listen_url'):
            self.assertIn(marker, html, marker)

    def test_band_link_keeps_its_colour_on_hover(self):
        from django.conf import settings
        css = (settings.BASE_DIR / 'static/css/pages/accounts__progress.css').read_text()
        self.assertIn('.counter-strip-link:hover', css)
