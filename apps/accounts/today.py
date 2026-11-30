"""What Today offers next: the daily reading after the pledge, and one
suggested action after the check-in."""
from django.urls import reverse

EXCERPT_LENGTH = 140


def todays_reading():
    """Today's Library reading for the pledge card: {'title', 'excerpt',
    'url', 'listen_url'}. It is free for everyone, so no lock is ever shown.
    `listen_url` is None when the reading has no narration."""
    from resources.audio_views import track_for_reflection
    from resources.reflections import todays_reflection

    reflection = todays_reflection()
    text = reflection.preview
    excerpt = text
    if len(text) > EXCERPT_LENGTH:
        excerpt = text[:EXCERPT_LENGTH].rsplit(' ', 1)[0] + '…'
    track = track_for_reflection(reflection)
    return {
        'title': reflection.title,
        'excerpt': excerpt,
        'url': reverse('resources:reflection_detail', args=[reflection.slug]),
        'listen_url': reverse('resources:audio_detail', args=[track.slug]) if track else None,
    }


def next_action(user, checkin):
    """The one thing Today suggests after a check-in:
    {'kind', 'title', 'body', 'url', 'cta'}, all strings. First match wins:
    support after a hard check-in, the court log when behind this week,
    today's program lesson, then two lines in the journal."""
    from .court_service import progress_card

    if checkin is not None and checkin.needs_support():
        return {
            'kind': 'support',
            'title': 'That sounds like a hard day',
            'body': 'You do not have to carry it alone. Anchor is free to talk to right now.',
            'url': reverse('accounts:coach_start_from_checkin', args=[checkin.id]),
            'cta': 'Talk it through with Anchor',
        }

    # The court log is the suggestion only for a member with a court
    # requirement: a Court plan, a court profile, or the court focus. Someone
    # who once logged a single meeting still sees the card, not this.
    court = progress_card(user)
    subscription = getattr(user, 'subscription', None)
    has_requirement = bool(court) and (
        court['has_profile'] or 'court' in (user.interests or [])
        or bool(subscription and subscription.is_court()))
    if has_requirement and court['week_count'] < court['required_per_week']:
        return {
            'kind': 'court',
            'title': f"{court['week_count']} of {court['required_per_week']} meetings logged this week",
            'body': 'Log each meeting the day you go, so your report is ready when you need it.',
            'url': reverse('accounts:court_attendance_create'),
            'cta': 'Log a meeting',
        }

    lesson = lesson_action(user)
    if lesson is not None:
        return lesson

    return {
        'kind': 'journal',
        'title': 'Two lines about today',
        'body': 'Write it down while it is fresh. Only you can read your journal.',
        'url': reverse('journal:create_entry'),
        'cta': 'Open journal',
    }


def lesson_action(user):
    """The program lesson to offer `user` today, as a next_action dict, or
    None: the open lesson of the program they are in, else Day 1 of the one
    program that fits them. A lesson that is done for today, waiting, behind
    Premium or finished gives None, never an upgrade prompt. A signed-out
    visitor is offered First 30 Days."""
    from resources.models import ProgramEnrollment
    from resources.program_service import active_enrollment, get_progress, suggested_program
    from resources.programs import get_program

    if not getattr(user, 'is_authenticated', False):
        program = get_program('first-30-days')
    else:
        enrollment = active_enrollment(user)
        if enrollment is not None:
            progress = get_progress(enrollment, user)
            if progress.next_status != 'current':
                return None
            lesson = enrollment.program.lesson(progress.next_day)
            return {
                'kind': 'lesson',
                'title': f'Day {progress.next_day}: {lesson.title}',
                'body': f'{enrollment.program.title}. One short lesson and one small action.',
                'url': reverse('resources:program_day', args=[enrollment.program.slug, progress.next_day]),
                'cta': 'Start · 5 min',
            }
        if ProgramEnrollment.objects.filter(user=user).exists():
            return None
        program = suggested_program(user)
    if program is None:
        return None
    return {
        'kind': 'lesson',
        'title': f'{program.title}: start Day 1',
        'body': f'One short lesson and one small action a day. The first {program.free_days} days are free.',
        'url': reverse('resources:program_detail', args=[program.slug]),
        'cta': 'Start · 5 min',
    }
