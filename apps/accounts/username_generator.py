# apps/accounts/username_generator.py
"""Generate friendly anonymous usernames for new signups.

The default username is intentionally not derived from the user's email
(privacy) and is intentionally human-readable rather than UUID-based
(less intimidating in the social feed).
"""
import random
import re

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

User = get_user_model()

WORDLIST = [
    'Friend',
    'NewMember',
    'Recovering',
    'Hopeful',
    'Brave',
    'Strong',
    'Anchored',
    'Steady',
    'Rising',
    'OneDay',
]

MAX_ATTEMPTS = 10


def generate_unique_username() -> str:
    """Return a unique username like 'Friend1234'.

    Tries a wordlist + 4-digit suffix up to MAX_ATTEMPTS times. Falls back to
    an extended 8-digit numeric suffix on persistent collision (vanishingly
    unlikely under normal load; this branch exists for test determinism and
    pathological collision scenarios).
    """
    for _ in range(MAX_ATTEMPTS):
        word = random.choice(WORDLIST)
        suffix = random.randint(1000, 9999)
        candidate = f'{word}{suffix}'
        if not User.objects.filter(username=candidate).exists():
            return candidate

    # Pathological collision case — extend suffix
    while True:
        candidate = f'Friend{random.randint(10_000_000, 99_999_999)}'
        if not User.objects.filter(username=candidate).exists():
            return candidate


# ---- Names a member chooses ------------------------------------------------

DEFAULT_USERNAME_RE = re.compile(r'^(%s)\d{4,8}$' % '|'.join(WORDLIST))
HANDLE_RE = re.compile(r'^[A-Za-z0-9_]+$')
# Names nobody may take. A member-chosen name is new to the product: until
# now every @name was machine-generated and could not claim to be anyone.
# RESERVED_STEMS match anywhere in the name, ignoring case and underscores,
# reading look-alike digits as letters and a capital I as an l
# ('MyRecoveryPaI', 'Support_1', 'Adm1n').
RESERVED_STEMS = ('admin', 'support', 'staff', 'moderator', 'official', 'helpdesk',
                  'recoverypal', 'probation', 'officer')
# RESERVED_HANDLES match the whole name after the same clean-up ('Anchor_',
# 'An0nymous'): the coach's name, and the labels the app prints on
# anonymous posts.
RESERVED_HANDLES = {'anchor', 'anonymous', 'someone', 'system', 'everyone'}


# Digits that read as letters: 'Adm1n', '5upport', 'M0derator'.
LOOKALIKE_DIGITS = str.maketrans('013457', 'oleast')


def _name_forms(name):
    """The spellings of `name` a reader could take it for: underscores gone,
    look-alike digits read as letters or dropped, and i read as l."""
    lowered = name.lower().replace('_', '')
    as_letters = re.sub(r'\d', '', lowered.translate(LOOKALIKE_DIGITS))
    digits_dropped = re.sub(r'\d', '', lowered)
    return {form.replace('i', 'l') for form in (as_letters, digits_dropped)}


def _looks_reserved(name):
    from django.conf import settings
    forms = _name_forms(name)
    official = getattr(settings, 'OFFICIAL_POST_USERNAME', '') or ''
    whole_names = set(RESERVED_HANDLES) | ({official.lower()} if official else set())
    if any(_name_forms(reserved) & forms for reserved in whole_names):
        return True
    return any(stem.replace('i', 'l') in form for stem in RESERVED_STEMS for form in forms)


# Calm, plain words. Nothing tied to a substance, a diagnosis or a faith.
HANDLE_ADJECTIVES = [
    'Steady', 'Quiet', 'Bright', 'Gentle', 'Patient', 'Brave', 'Kind', 'Clear',
    'Calm', 'Open', 'Early', 'Rooted', 'Sturdy', 'Warm', 'Honest', 'Hopeful',
    'Rested', 'Willing', 'Present', 'Level',
]
HANDLE_NOUNS = [
    'Heron', 'River', 'Cedar', 'Harbor', 'Meadow', 'Sparrow', 'Maple', 'Tide',
    'Lantern', 'Trail', 'Orchard', 'Finch', 'Summit', 'Willow', 'Canyon',
    'Morning', 'Compass', 'Juniper', 'Prairie', 'Birch',
]


def is_default_username(username):
    """True for a name this module generated at signup (e.g. 'Friend1234')."""
    return bool(DEFAULT_USERNAME_RE.match(username or ''))


def suggest_handles(n=3):
    """`n` unused names like 'SteadyHeron': no digits, nothing personal."""
    taken = {name.lower() for name in User.objects.values_list('username', flat=True)}
    names = [a + b for a in HANDLE_ADJECTIVES for b in HANDLE_NOUNS
             if (a + b).lower() not in taken]
    return random.sample(names, min(n, len(names)))


def clean_handle(raw, user):
    """The name `user` asked for, stripped, or ValidationError saying why not."""
    name = (raw or '').strip()
    if not 3 <= len(name) <= 20:
        raise ValidationError('Use 3 to 20 characters.')
    if not HANDLE_RE.match(name):
        raise ValidationError('Use letters, numbers and underscores only.')
    if _looks_reserved(name):
        raise ValidationError("That name isn't available.")
    # A generated-looking name ('Friend1234') can only be a member's own: one
    # that another member gave up may still be in old notification links.
    if is_default_username(name) and name.lower() != user.username.lower():
        raise ValidationError("That name isn't available.")
    if User.objects.filter(username__iexact=name).exclude(pk=user.pk).exists():
        raise ValidationError('That name is taken. Try another.')
    return name


def save_handle(user, name):
    """Give `user` the (already cleaned) name. False when another member took
    the same spelling in the moment between the check and the save."""
    from django.db import IntegrityError, transaction
    previous = user.username
    user.username = name
    try:
        with transaction.atomic():
            user.save(update_fields=['username'])
    except IntegrityError:
        user.username = previous
        return False
    return True
