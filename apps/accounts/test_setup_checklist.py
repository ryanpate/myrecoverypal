"""The five-item setup list on Today for the welcome arm of welcome_flow."""
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts import welcome
from apps.accounts.events import record
from apps.accounts.models import User
from apps.accounts.setup_checklist import FOCUS_CHOICES, setup_items, setup_summary
from apps.accounts.test_welcome_flow import all_signups_get


def member(username, arm):
    all_signups_get(arm)
    user = User.objects.create_user(username, f'{username.lower()}@example.com', 'pw')
    welcome.variant_for(user)
    return user


class SetupDataTest(TestCase):
    def test_a_new_member_has_five_items_none_done(self):
        user = member('Friend1234', 'welcome')
        items = setup_items(user)
        self.assertEqual([i['key'] for i in items], ['name', 'date', 'reason', 'picture', 'focus'])
        self.assertEqual([i['done'] for i in items], [False] * 5)
        self.assertEqual(items[0]['hint'], "So the feed doesn't call you Friend1234")
        self.assertEqual(items[2]['url'], reverse('accounts:setup_item', args=['reason']))
        self.assertEqual(setup_summary(user)['done'], 0)
        self.assertEqual(setup_summary(user)['total'], 5)

    def test_each_field_ticks_its_item(self):
        user = member('Friend1234', 'welcome')
        user.username, user.pledge_reason, user.interests = 'SteadyHeron', 'my kids', ['alcohol']
        user.sobriety_date = '2026-11-01'
        user.save()
        done = {i['key']: i['done'] for i in setup_items(user)}
        self.assertEqual(done, {'name': True, 'date': True, 'reason': True, 'picture': False, 'focus': True})
        self.assertEqual(setup_summary(user)['done'], 4)

    def test_control_arm_and_untested_members_get_no_list(self):
        self.assertIsNone(setup_summary(member('Friend1234', 'control')))
        outsider = User.objects.create_user('Brave5678', 'b@example.com', 'pw')
        self.assertIsNone(setup_summary(outsider))

    def test_a_dismissed_list_stays_gone(self):
        user = member('Friend1234', 'welcome')
        record(user, 'setup_dismissed')
        self.assertIsNone(setup_summary(user))

    def test_focus_choices_cover_every_program_track_and_court(self):
        self.assertEqual([key for key, _ in FOCUS_CHOICES],
                         ['alcohol', 'opioids', 'stimulants', 'cannabis', 'gambling', 'family', 'court'])

    def test_a_finished_list_disappears(self):
        user = member('SteadyHeron', 'welcome')
        user.pledge_reason, user.interests = 'my kids', ['alcohol']
        user.sobriety_date, user.avatar = '2026-11-01', 'avatars/medallion-dove.webp'
        user.save()
        self.assertIsNone(setup_summary(user))


import shutil  # noqa: E402
import tempfile  # noqa: E402

from django.utils import timezone  # noqa: E402

from apps.accounts.ab_testing import ABTestConversion  # noqa: E402
from apps.accounts.models import FeatureEvent  # noqa: E402

MEDIA = tempfile.mkdtemp()


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False, MEDIA_ROOT=MEDIA)
class SetupPagesTest(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.user = member('Friend1234', 'welcome')
        self.client.force_login(self.user)

    def fresh(self):
        return User.objects.get(pk=self.user.pk)

    def post(self, key, data):
        return self.client.post(reverse('accounts:setup_item', args=[key]), data)

    def test_card_shows_progress_for_the_welcome_arm(self):
        response = self.client.get(reverse('accounts:progress'))
        self.assertContains(response, 'Make it yours · 0 of 5')
        self.assertContains(response, reverse('accounts:setup_item', args=['picture']))

    def test_no_card_for_the_control_arm(self):
        self.client.force_login(member('Brave5678', 'control'))
        self.assertNotContains(self.client.get(reverse('accounts:progress')), 'Make it yours')

    def test_each_page_renders_its_heading(self):
        for key, heading in (('name', 'Pick your name'), ('date', 'Add your start date'),
                             ('reason', 'Say who it&#x27;s for'), ('picture', 'Choose a picture'),
                             ('focus', 'Tell us what you&#x27;re working on')):
            response = self.client.get(reverse('accounts:setup_item', args=[key]))
            self.assertContains(response, heading)
            self.assertContains(response, 'Back to Today')

    def test_name(self):
        self.assertRedirects(self.post('name', {'handle': 'SteadyHeron'}),
                             reverse('accounts:progress'), fetch_redirect_response=False)
        self.assertEqual(self.fresh().username, 'SteadyHeron')
        self.assertTrue(ABTestConversion.objects.filter(conversion_type='chose_name').exists())
        self.assertEqual(list(FeatureEvent.objects.filter(feature='setup_item').values_list('slug', flat=True)),
                         ['name'])

    def test_a_taken_name_shows_the_message(self):
        User.objects.create_user('QuietRiver', 'q@example.com', 'pw')
        response = self.post('name', {'handle': 'quietriver'})
        self.assertContains(response, 'That name is taken. Try another.')
        self.assertEqual(self.fresh().username, 'Friend1234')

    def test_date(self):
        self.post('date', {'sobriety_date': '2026-11-01'})
        self.assertEqual(str(self.fresh().sobriety_date), '2026-11-01')

    def test_a_future_date_is_refused_with_a_message(self):
        future = (timezone.localdate() + timezone.timedelta(days=3)).isoformat()
        response = self.post('date', {'sobriety_date': future})
        self.assertContains(response, 'Choose today or an earlier date.')
        self.assertIsNone(self.fresh().sobriety_date)

    def test_reason_is_trimmed_to_120_characters(self):
        self.post('reason', {'pledge_reason': '  ' + 'x' * 200})
        self.assertEqual(len(self.fresh().pledge_reason), 120)

    def test_choosing_a_medallion_sets_the_avatar(self):
        self.post('picture', {'medallion': 'lighthouse'})
        self.assertTrue(self.fresh().avatar.name.endswith('.webp'))
        self.assertIn('lighthouse', self.fresh().avatar.name)

    def test_unknown_medallion_or_key_changes_nothing(self):
        self.assertEqual(self.post('picture', {'medallion': '../x'}).status_code, 400)
        self.assertFalse(self.fresh().avatar)
        self.assertEqual(self.client.get(reverse('accounts:setup_item', args=['nope'])).status_code, 404)

    def test_focus_keeps_only_known_choices(self):
        self.post('focus', {'focus': ['opioids', 'made-up']})
        self.assertEqual(self.fresh().interests, ['opioids'])

    def test_court_focus_turns_on_the_court_card(self):
        self.assertIsNone(self.client.get(reverse('accounts:progress')).context['court_card'])
        self.post('focus', {'focus': ['court']})
        card = self.client.get(reverse('accounts:progress')).context['court_card']
        self.assertEqual((card['week_count'], card['required_per_week']), (0, 3))

    def test_an_empty_submission_asks_again_and_saves_nothing(self):
        for key, data in (('reason', {'pledge_reason': '  '}), ('picture', {})):
            self.assertEqual(self.post(key, data).status_code, 200)
        self.assertEqual(FeatureEvent.objects.filter(feature='setup_item').count(), 0)

    def test_hiding_the_list(self):
        self.assertEqual(self.client.get(reverse('accounts:setup_dismiss')).status_code, 405)
        self.client.post(reverse('accounts:setup_dismiss'))
        self.assertNotContains(self.client.get(reverse('accounts:progress')), 'Make it yours')

    def test_name_can_be_changed_from_edit_profile(self):
        response = self.client.get(reverse('accounts:edit_profile'))
        self.assertContains(response, 'name="handle"')
        data = {'handle': 'QuietRiver', 'email': self.user.email, 'first_name': '', 'last_name': ''}
        self.client.post(reverse('accounts:edit_profile'), data)
        self.assertEqual(self.fresh().username, 'QuietRiver')

    def test_a_bad_name_on_edit_profile_is_an_error_not_a_save(self):
        data = {'handle': 'a b', 'email': self.user.email}
        response = self.client.post(reverse('accounts:edit_profile'), data)
        self.assertContains(response, 'Use letters, numbers and underscores only.')
        self.assertEqual(self.fresh().username, 'Friend1234')

    def test_a_member_with_an_older_style_name_can_still_save_settings(self):
        for legacy in ('john.smith', 'a-b', 'x' * 25, 'admin_old', 'jo'):
            user = User.objects.create_user(legacy, f'{len(legacy)}{legacy[:2]}@example.com', 'pw')
            self.client.force_login(user)
            self.client.post(reverse('accounts:edit_profile'),
                             {'handle': legacy, 'email': user.email, 'bio': 'saved'})
            user.refresh_from_db()
            self.assertEqual((user.username, user.bio), (legacy, 'saved'), legacy)

    def test_edit_profile_says_which_name_members_see_and_links_the_other_pages(self):
        html = self.client.get(reverse('accounts:edit_profile')).content.decode()
        self.assertIn('members see it in place of your name', html)
        self.assertIn(reverse('accounts:setup_item', args=['focus']), html)
        self.assertIn(reverse('accounts:setup_item', args=['picture']), html)

    def test_name_page_tells_a_member_with_a_first_name_what_others_see(self):
        User.objects.filter(pk=self.user.pk).update(first_name='Dana')
        html = self.client.get(reverse('accounts:setup_item', args=['name'])).content.decode()
        self.assertIn('Members currently see', html)
        self.assertNotIn('real name', html)

    def test_focus_can_be_cleared_which_removes_the_court_card(self):
        self.post('focus', {'focus': ['court']})
        self.assertRedirects(self.post('focus', {}), reverse('accounts:progress'), fetch_redirect_response=False)
        self.assertEqual(self.fresh().interests, [])
        self.assertIsNone(self.client.get(reverse('accounts:progress')).context['court_card'])

    def test_copy_is_accurate_about_who_sees_what(self):
        self.assertContains(self.client.get(reverse('accounts:setup_item', args=['focus'])),
                            'Other members never see this')
        self.assertContains(self.client.get(reverse('accounts:setup_item', args=['date'])),
                            'Members can see your day count')

    def test_a_replaced_picture_is_deleted(self):
        import os
        self.post('picture', {'medallion': 'dove'})
        first = self.fresh().avatar.path
        self.assertTrue(os.path.exists(first))
        self.post('picture', {'medallion': 'lighthouse'})
        self.assertFalse(os.path.exists(first))
        self.assertTrue(os.path.exists(self.fresh().avatar.path))

    def test_losing_a_race_for_a_name_is_a_message_not_an_error_page(self):
        from unittest import mock
        from django.db import IntegrityError
        with mock.patch.object(User, 'save', side_effect=IntegrityError):
            response = self.post('name', {'handle': 'SteadyHeron'})
        self.assertContains(response, 'That name is taken. Try another.')

    def test_suggested_members_page_works_after_choosing_a_focus(self):
        self.post('focus', {'focus': ['opioids', 'court']})
        self.assertEqual(self.client.get(reverse('accounts:suggested_users')).status_code, 200)
