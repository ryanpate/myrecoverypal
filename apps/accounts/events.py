"""Record that a member used a feature today. See event_models.FeatureEvent."""
import logging

from django.db import InterfaceError, OperationalError, transaction
from django.utils import timezone

logger = logging.getLogger(__name__)

FEATURES = (
    'visit', 'audio_play', 'reflection_view', 'program_day_view',
    'library_view', 'sos_view', 'workbook_download', 'anchor_cap_hit',
    'welcome_shown', 'welcome_skipped', 'setup_item', 'setup_dismissed',
)


def record(user, feature, slug=''):
    """Note that `user` used `feature` today. True when a new row was written.

    Logging must not be able to break the page that calls it, so every error
    is swallowed except a dropped database connection. That one is re-raised:
    the request middleware retries it, and hiding it here would leave the
    view with a transaction it can no longer use.
    """
    if not getattr(user, 'is_authenticated', False) or feature not in FEATURES:
        return False
    from .models import FeatureEvent
    try:
        # Own savepoint: with ATOMIC_REQUESTS a failed INSERT would otherwise
        # poison the caller's transaction.
        with transaction.atomic():
            _, created = FeatureEvent.objects.get_or_create(
                user=user, feature=feature, slug=slug[:120], day=timezone.localdate())
        return created
    except (OperationalError, InterfaceError):
        raise
    except Exception:
        logger.warning('could not record feature event %s', feature)
        return False
