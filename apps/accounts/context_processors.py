# apps/accounts/context_processors.py
"""
Context processors for making subscription data available in all templates
"""


def subscription_context(request):
    """
    Makes user subscription status available in all templates
    """
    context = {
        'hard_day': False,
        'user_subscription': None,
        'is_premium_user': False,
        'is_court_user': False,
        'has_court_log': False,
        'is_free_user': True,
    }

    try:
        if request.user.is_authenticated and hasattr(request.user, 'subscription'):
            subscription = request.user.subscription
            context.update({
                'user_subscription': subscription,
                'is_premium_user': subscription.is_premium(),
                'is_court_user': subscription.is_court(),
                # Free = no active paid plan. Checking tier == 'free' let a
                # lapsed Premium/Court member (tier unchanged, status expired)
                # keep Premium-only content such as the progress analytics.
                # Active Supporters keep their current (ungated) experience.
                'is_free_user': not (subscription.is_premium() or subscription.is_supporter()),
            })
            # The trial countdown ("Upgrade Now") is the one upsell on every
            # page. Members who would see it get none on the day of a hard
            # check-in or the morning after, when Anchor follows up.
            if (subscription.status == 'trialing' and subscription.trial_end
                    and not subscription.stripe_subscription_id):
                from datetime import timedelta
                from django.db.models import Q
                from django.utils import timezone
                yesterday = timezone.localdate() - timedelta(days=1)
                context['hard_day'] = request.user.daily_checkins.filter(
                    Q(mood__lte=2) | Q(craving_level__gte=3), date__gte=yesterday).exists()
    except Exception:
        # Handle case where subscription doesn't exist
        pass

    # Court nav links go to the member's own log (not the sales page) once
    # they subscribe or log a first meeting; logging is free.
    if request.user.is_authenticated:
        context['has_court_log'] = (
            context['is_court_user']
            or request.user.meeting_attendances.exists()
        )

    return context


def csp_nonce(request):
    """The per-request nonce every inline <script> must carry (see
    ContentSecurityPolicyMiddleware)."""
    return {'csp_nonce': getattr(request, 'csp_nonce', '')}
