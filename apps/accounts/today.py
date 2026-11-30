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
