"""Choosing a name: suggestions, validation and spotting a generated one."""
from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.accounts.models import User
from apps.accounts.username_generator import (
    clean_handle, generate_unique_username, is_default_username, suggest_handles,
)


class HandleTest(TestCase):
    def test_suggestions_are_unused_and_have_no_digits(self):
        User.objects.create_user('SteadyHeron', 'taken@example.com', 'pw')
        names = suggest_handles(3)
        self.assertEqual(len(set(names)), 3)
        for name in names:
            self.assertRegex(name, r'^[A-Za-z]{6,20}$')
            self.assertFalse(User.objects.filter(username__iexact=name).exists())

    def test_suggestions_pass_their_own_validation(self):
        me = User.objects.create_user('Friend1234', 'b@example.com', 'pw')
        for name in suggest_handles(3):
            self.assertEqual(clean_handle(name, me), name)

    def test_clean_handle_messages(self):
        User.objects.create_user('QuietRiver', 'a@example.com', 'pw')
        me = User.objects.create_user('Friend1234', 'b@example.com', 'pw')
        cases = {
            'ab': 'Use 3 to 20 characters.',
            'x' * 21: 'Use 3 to 20 characters.',
            '': 'Use 3 to 20 characters.',
            'has space': 'Use letters, numbers and underscores only.',
            'me@x.com': 'Use letters, numbers and underscores only.',
            'sam🙂x': 'Use letters, numbers and underscores only.',
            'séverine': 'Use letters, numbers and underscores only.',
            'quietriver': 'That name is taken. Try another.',
            'Admin': "That name isn't available.",
            'MyRecoveryPal': "That name isn't available.",
        }
        for raw, message in cases.items():
            with self.assertRaisesMessage(ValidationError, message):
                clean_handle(raw, me)

    def test_clean_handle_accepts_a_good_name_and_the_members_own(self):
        me = User.objects.create_user('Friend1234', 'b@example.com', 'pw')
        self.assertEqual(clean_handle('  Sam_91 ', me), 'Sam_91')
        self.assertEqual(clean_handle('friend1234', me), 'friend1234')

    def test_is_default_username(self):
        self.assertTrue(is_default_username('Hopeful2291'))
        self.assertTrue(is_default_username('Friend12345678'))
        self.assertTrue(is_default_username(generate_unique_username()))
        self.assertFalse(is_default_username('SteadyHeron'))
        self.assertFalse(is_default_username('Friend'))

    def test_names_that_look_official_or_anonymous_are_refused(self):
        me = User.objects.create_user('Friend1234', 'b@example.com', 'pw')
        for raw in ('Admin_', 'Support1', 'Support_Team', 'MyRecoveryPal_', 'MyRecoveryPaI',
                    'Moderator1', 'ProbationOfficer', 'Anonymous', 'someone', 'Staff_Sam', 'Official_News'):
            with self.assertRaisesMessage(ValidationError, "That name isn't available.", msg=raw):
                clean_handle(raw, me)

    def test_a_generated_looking_name_cannot_be_claimed(self):
        """A member who renames frees 'Friend1234'; old links still point at it."""
        me = User.objects.create_user('SteadyHeron', 'b@example.com', 'pw')
        with self.assertRaisesMessage(ValidationError, "That name isn't available."):
            clean_handle('Friend1234', me)

    def test_ordinary_names_near_the_reserved_words_still_work(self):
        me = User.objects.create_user('Friend1234', 'b@example.com', 'pw')
        for raw in ('AnchoredSam', 'Sam_91', 'QuietRiver', 'Stanford'):
            self.assertEqual(clean_handle(raw, me), raw)

    def test_look_alike_digits_and_padding_do_not_get_past_the_reserved_names(self):
        me = User.objects.create_user('Friend1234', 'b@example.com', 'pw')
        for raw in ('Adm1n', 'adm1n_team', '5upport', 'Supp0rt', '5taff', 'M0derator', '0fficial',
                    'MyRec0veryPal', 'Anchor_', 'Anchor1', '_anchor_', 'An0nymous', 'S0me0ne', 'Sy5tem'):
            with self.assertRaisesMessage(ValidationError, "That name isn't available.", msg=raw):
                clean_handle(raw, me)

    def test_generated_names_and_suggestions_are_not_caught_by_the_look_alike_check(self):
        from apps.accounts.username_generator import (
            HANDLE_ADJECTIVES, HANDLE_NOUNS, WORDLIST, _looks_reserved)
        for word in WORDLIST:
            for digits in ('1234', '4057', '5731', '0000', '13457'):
                self.assertFalse(_looks_reserved(word + digits), word + digits)
        for adjective in HANDLE_ADJECTIVES:
            for noun in HANDLE_NOUNS:
                self.assertFalse(_looks_reserved(adjective + noun), adjective + noun)
