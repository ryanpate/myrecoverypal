"""The "Make it yours" list on Today: five small things, each of which shows
up somewhere straight away. Shown to the welcome arm of the welcome_flow test
until it is finished or hidden."""
from django.urls import reverse

from . import welcome
from .username_generator import is_default_username

# What a member is working on. Each key except 'court' matches a program
# track (resources.program_service.suggested_program); 'court' turns on the
# court attendance card on Today (court_service.progress_card).
FOCUS_CHOICES = [
    ('alcohol', 'Alcohol'),
    ('opioids', 'Opioids'),
    ('stimulants', 'Stimulants'),
    ('cannabis', 'Cannabis'),
    ('gambling', 'Gambling'),
    ('family', 'Someone I love is struggling'),
    ('court', 'I need to log meetings for court'),
]
FOCUS_KEYS = [key for key, _ in FOCUS_CHOICES]

# Medallion photos a member can use as their picture, no personal photo
# needed. Files live in static/images/badges/home/<name>.webp.
MEDALLIONS = [
    'anchor', 'antique', 'artdeco', 'blossom', 'celestial', 'classic', 'dove',
    'emerald', 'lighthouse', 'midnight', 'mountain', 'obsidian', 'olive', 'onyx',
    'parchment', 'pearl', 'phoenix', 'rosegold', 'sapphire', 'silver',
    'stainedglass', 'sunrise', 'sunset', 'winter',
]


def setup_items(user):
    """The five items, in order, each {'key', 'label', 'hint', 'done', 'url'}."""
    rows = [
        ('name', 'Pick your name', f"So the feed doesn't call you {user.username}",
         not is_default_username(user.username)),
        ('date', 'Add your start date', 'Starts your day counter', bool(user.sobriety_date)),
        ('reason', "Say who it's for", 'Shows on your daily pledge', bool(user.pledge_reason)),
        ('picture', 'Choose a picture', 'A medallion works. No photo needed', bool(user.avatar)),
        ('focus', "Tell us what you're working on", "We'll suggest one program", bool(user.interests)),
    ]
    return [{'key': key, 'label': label, 'hint': hint, 'done': done,
             'url': reverse('accounts:setup_item', args=[key])}
            for key, label, hint, done in rows]


def setup_summary(user):
    """{'items', 'done', 'total'} for the card on Today, or None when there is
    nothing to show: not in the welcome arm, all done, or hidden by the member."""
    if not welcome.in_welcome_arm(user):
        return None
    if user.feature_events.filter(feature='setup_dismissed').exists():
        return None
    items = setup_items(user)
    done = sum(1 for item in items if item['done'])
    if done == len(items):
        return None
    return {'items': items, 'done': done, 'total': len(items)}
