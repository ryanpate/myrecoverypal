"""The welcome_flow A/B test: does a one-screen welcome (pick a name, add a
start date) plus a short setup list on Today beat landing straight on Today?

Start it with `python manage.py init_welcome_test`, stop it with `--stop`.
Only members who sign up while it runs are assigned. Read it with
`python manage.py engagement_report` (section "WELCOME TEST").
"""
import logging

logger = logging.getLogger(__name__)

TEST_NAME = 'welcome_flow'
CONTROL = 'control'
VARIANT = 'welcome'
EVENTS = ('completed_onboarding', 'chose_name', 'first_pledge', 'first_checkin',
          'day_1_return', 'day_7_return')


def setup_test():
    """Create (or fetch) the test with two equally weighted variants."""
    from .ab_testing import ABTest, ABTestVariant
    test, _ = ABTest.objects.get_or_create(
        name=TEST_NAME,
        defaults={'description': 'Signup lands on Today (control) vs. a one-screen welcome '
                                 'and a setup list on Today.'},
    )
    ABTestVariant.objects.get_or_create(
        test=test, name=CONTROL,
        defaults={'weight': 1, 'description': 'Signup lands on Today, as before.'})
    ABTestVariant.objects.get_or_create(
        test=test, name=VARIANT,
        defaults={'weight': 1, 'description': 'Welcome screen after signup, then a setup list on Today.'})
    return test


def variant_for(user):
    """Assign `user` on first call. None when the test is not running.
    Never raises: an experiment must not be able to break signup."""
    try:
        from .ab_testing import ABTestingService
        return ABTestingService.get_variant(user, TEST_NAME)
    except Exception:
        logger.warning('welcome test assignment failed')
        return None


def in_welcome_arm(user):
    """True for a member already assigned to the welcome arm. Never assigns."""
    from .ab_testing import ABTestAssignment
    return ABTestAssignment.objects.filter(
        user=user, test__name=TEST_NAME, variant__name=VARIANT).exists()


def destination_after_signup(user):
    """URL name a brand-new member is sent to when nothing else claims them."""
    return 'accounts:welcome' if in_welcome_arm(user) else 'accounts:progress'


def track(user, event):
    """Record a test event for `user` if they are in the test. Never raises."""
    if user is None or event not in EVENTS:
        return False
    try:
        from .ab_testing import ABTestingService
        return ABTestingService.track_conversion(user, TEST_NAME, event)
    except Exception:
        logger.warning('welcome test track(%s) failed', event)
        return False
