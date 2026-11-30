"""{% program_progress_card %}: "continue your program" card for the progress home."""
from django import template

from resources.program_service import active_enrollment, get_progress, suggested_program

register = template.Library()


@register.inclusion_tag('resources/programs/_progress_card.html', takes_context=True)
def program_progress_card(context):
    user = context.get('user')
    if not getattr(user, 'is_authenticated', False):
        return {'show': False}
    enrollment = active_enrollment(user)
    if enrollment is not None:
        return {'show': True, 'program': enrollment.program,
                'progress': get_progress(enrollment, user)}
    # Not enrolled in anything yet: offer the one program that fits them.
    program = suggested_program(user)
    if program is not None:
        from resources.models import ProgramEnrollment
        if not ProgramEnrollment.objects.filter(user=user).exists():
            return {'show': True, 'program': program, 'progress': None}
    return {'show': False}
