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
