# apps/accounts/payment_views.py
"""
Payment and subscription views for Stripe integration
"""
import stripe
import hashlib
import json
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.conf import settings
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape
from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
import logging

from .payment_models import (
    Subscription, Transaction, PaymentMethod,
    Invoice, SubscriptionPlan
)
from .email_service import send_email
from apps.core.analytics import queue_begin_checkout, queue_ga_event

logger = logging.getLogger(__name__)

# Initialize Stripe
stripe.api_key = settings.STRIPE_SECRET_KEY


def pricing(request):
    """
    Pricing page showing available subscription plans.
    Public (no login required) so prospects can see prices before signing up
    and search engines can index it — it's in the sitemap.
    """
    plans = SubscriptionPlan.objects.filter(is_active=True).order_by('sort_order')

    # Get user's current subscription
    user_subscription = None
    if hasattr(request.user, 'subscription'):
        user_subscription = request.user.subscription

    # Each card needs its own plan reference so the checkout button sends the
    # right plan_id. Premium renders one card with a monthly/annual toggle.
    premium_monthly_plan = plans.filter(tier='premium', billing_period='monthly').first()
    premium_yearly_plan = plans.filter(tier='premium', billing_period='yearly').first()
    court_monthly_plan = plans.filter(tier='court', billing_period='monthly').first()
    court_yearly_plan = plans.filter(tier='court', billing_period='yearly').first()
    supporter_monthly_plan = plans.filter(tier='supporter', billing_period='monthly').first()

    from .court_purchase import SINGLE_REPORT_PRICE_CENTS
    context = {
        'plans': plans,
        'user_subscription': user_subscription,
        'premium_monthly_plan': premium_monthly_plan,
        'premium_yearly_plan': premium_yearly_plan,
        'court_monthly_plan': court_monthly_plan,
        'court_yearly_plan': court_yearly_plan,
        'supporter_monthly_plan': supporter_monthly_plan,
        'single_report_price': SINGLE_REPORT_PRICE_CENTS / 100,
        'card_trial_eligible': bool(user_subscription and user_subscription.card_trial_eligible()),
        'stripe_publishable_key': settings.STRIPE_PUBLISHABLE_KEY,
    }
    from .founding_offer import context_for
    context.update(context_for(request.user, premium_yearly_plan))
    # Personalize the top of the page around the member's own streak.
    user = request.user
    if user.is_authenticated and not user.has_streak_protection():
        context['own_streak'] = max(user.get_pledge_streak(), user.get_checkin_streak())
    return render(request, 'accounts/pricing.html', context)


CARD_TRIAL_DAYS = 7


class AlreadySubscribed(Exception):
    """The member already has a plan that bills; another checkout would charge twice."""


APPLE_MANAGE_MESSAGE = ('Your plan is billed through Apple. To change it, open Settings on your '
                        'iPhone, tap your name, then Subscriptions.')


def _already_subscribed_message(user):
    """For the one-click email links: never switch a plan from a GET."""
    if user.subscription.subscription_source == 'apple':
        return APPLE_MANAGE_MESSAGE
    return 'You already have a paid plan. To change it, choose the new plan on the Pricing page.'


def _plan_for_price(price_id):
    return SubscriptionPlan.objects.filter(stripe_price_id=price_id).first() if price_id else None


def _switch_blocker(sub, plan):
    """Why this member can't move their Stripe subscription to `plan`, or ''."""
    if sub.subscription_source == 'apple':
        return APPLE_MANAGE_MESSAGE
    if not sub.stripe_subscription_id or sub.status not in ('active', 'trialing', 'past_due'):
        return "You don't have a plan to switch. Choose a plan on the Pricing page."
    if sub.status == 'past_due':
        return ("Your last payment didn't go through. Update your card under Manage "
                "Subscription, then switch plans.")
    if not plan.stripe_price_id:
        return "That plan isn't available right now. Please try again later."
    if sub.stripe_price_id == plan.stripe_price_id or (
            sub.tier == plan.tier and sub.billing_period == plan.billing_period):
        return "You're already on this plan."
    return ''


def _ends_trial(status, plan):
    """The card trial is a Premium trial: moving to another tier ends it."""
    return status == 'trialing' and plan.tier != 'premium'


def _switch_message(sub, plan):
    period = 'year' if plan.billing_period == 'yearly' else 'month'
    message = f'Switch to {plan.name} (${plan.price}/{period})? '
    if _ends_trial(sub.status, plan):
        return message + f"Your free trial ends now and you'll be charged ${plan.price} today."
    return message + ('Today you pay the difference for the rest of this billing period, '
                      'or get credit toward your next bill if the new plan costs less.')


def has_live_subscription(user):
    """A paid plan that is still billing: a Stripe subscription Stripe hasn't
    ended, or an active Apple one. The Customer Portal can't switch plans, so
    checkout would open a second subscription alongside it."""
    sub = getattr(user, 'subscription', None)
    if not sub:
        return False
    if sub.stripe_subscription_id and sub.status in ('active', 'trialing', 'past_due'):
        return True
    return sub.subscription_source == 'apple' and sub.tier != 'free' and sub.is_active()


def _build_checkout_session(request, plan, coupon=None):
    """Create a Stripe Checkout session for `plan`, reusing/creating the user's
    Stripe customer. Shared by the POST endpoint (pricing page), the one-click
    'Keep Premium' link, and the win-back link (which passes a coupon). Returns
    the Stripe session object; raises on Stripe errors (caller handles), and
    AlreadySubscribed if the member already has a plan that bills.
    """
    if has_live_subscription(request.user):
        raise AlreadySubscribed()
    subscription = getattr(request.user, 'subscription', None)
    stripe_customer_id = subscription.stripe_customer_id if subscription else None

    if not stripe_customer_id:
        customer = stripe.Customer.create(
            email=request.user.email,
            metadata={'user_id': request.user.id, 'username': request.user.username},
        )
        stripe_customer_id = customer.id
        if not subscription:
            subscription = Subscription.objects.create(
                user=request.user, stripe_customer_id=stripe_customer_id
            )
        else:
            subscription.stripe_customer_id = stripe_customer_id
            subscription.save()

    sub_metadata = {
        'user_id': str(request.user.id),
        'plan_id': str(plan.id),
        'tier': plan.tier,
    }
    subscription_data = {'metadata': sub_metadata}
    # Premium's trial is a 7-day, card-required Stripe trial, offered once to
    # people who have never had a trial. Checkout always collects the card.
    if plan.tier == 'premium' and subscription and subscription.card_trial_eligible():
        subscription_data['trial_period_days'] = CARD_TRIAL_DAYS
    # Never grant a SECOND free trial. Legacy accounts got an automatic app
    # trial at signup (before 2026-09-26): align Stripe's trial_end to whatever
    # they have LEFT, so they're billed exactly when the free period they were
    # promised ends. If that's gone (or <48h out, Stripe's minimum), they
    # subscribe and are billed now.
    elif subscription and not subscription.stripe_subscription_id and subscription.trial_end:
        min_trial_end = timezone.now() + timedelta(hours=48)
        if subscription.trial_end > min_trial_end:
            subscription_data['trial_end'] = int(subscription.trial_end.timestamp())

    session_kwargs = dict(
        customer=stripe_customer_id,
        payment_method_types=['card'],
        line_items=[{'price': plan.stripe_price_id, 'quantity': 1}],
        mode='subscription',
        success_url=request.build_absolute_uri(
            reverse('accounts:payment_success')
        ) + '?session_id={CHECKOUT_SESSION_ID}',
        cancel_url=request.build_absolute_uri(reverse('accounts:payment_canceled')),
        metadata={'user_id': request.user.id, 'plan_id': plan.id},
        subscription_data=subscription_data,
    )
    if coupon:
        session_kwargs['discounts'] = [{'coupon': coupon}]
    # A double-click or a retried request within the same minute gets the
    # same Checkout Session back instead of a second one. The key covers every
    # parameter, so a different plan or coupon is never mistaken for a repeat.
    fingerprint = json.dumps(session_kwargs, sort_keys=True, default=str)
    minute = int(timezone.now().timestamp() // 60)
    checkout_session = stripe.checkout.Session.create(
        **session_kwargs,
        idempotency_key=hashlib.sha256(f'{fingerprint}:{minute}'.encode()).hexdigest(),
    )
    if plan.tier == 'premium':
        from . import trial_experiment as trial_ab
        trial_ab.track(request.user, trial_ab.BEGAN_CHECKOUT, {'period': plan.billing_period})
    return checkout_session


# Stripe coupon for win-back offers: 50% off for the first 3 months. Stable id
# so it's created once and reused. percent_off + repeating gives churned users
# a real low-cost taste back, which converts better than a one-time discount.
WINBACK_COUPON_ID = 'winback50_3mo'


def _get_winback_coupon():
    """Get-or-create the 50%-off-for-3-months win-back coupon. Returns the
    coupon id, or None on Stripe error (caller falls back to full price)."""
    try:
        return stripe.Coupon.retrieve(WINBACK_COUPON_ID).id
    except stripe.error.InvalidRequestError:
        try:
            return stripe.Coupon.create(
                id=WINBACK_COUPON_ID, percent_off=50, duration='repeating',
                duration_in_months=3, name='Welcome back — 50% off 3 months',
            ).id
        except Exception as e:
            logger.error(f'winback coupon create failed: {e}')
            return None
    except Exception as e:
        logger.error(f'winback coupon retrieve failed: {e}')
        return None


def _queue_plan_checkout(request, plan):
    """begin_checkout for the one-click links that redirect straight to Stripe."""
    queue_begin_checkout(request, int(round(float(plan.price) * 100)),
                         plan.stripe_price_id or plan.tier, plan.name,
                         item_category=plan.tier, item_variant=plan.billing_period)


@login_required
def founding_offer(request):
    """Claim the founding-member offer: annual Premium with the first year
    discounted (apps/accounts/founding_offer.py). GET so it works from an
    email button. Ineligible or expired -> pricing page with a note; Stripe
    trouble -> pricing page too, never a dead end."""
    from . import founding_offer as offer
    if not offer.is_eligible(request.user):
        if not offer.is_active():
            messages.info(request, 'The founding-member offer has ended. Thank you for being here early.')
        else:
            messages.info(request, 'The founding-member offer is for members who aren\'t already on Premium.')
        return redirect('accounts:pricing')
    plan = SubscriptionPlan.objects.filter(tier='premium', billing_period='yearly', is_active=True).first()
    if not plan:
        return redirect('accounts:pricing')
    try:
        coupon = offer.get_coupon()
        checkout_session = _build_checkout_session(request, plan, coupon=coupon)
        _queue_plan_checkout(request, plan)
        return redirect(checkout_session.url)
    except AlreadySubscribed:
        messages.info(request, _already_subscribed_message(request.user))
        return redirect('accounts:subscription_management')
    except Exception as e:
        logger.error(f'founding offer checkout error for user {request.user.id}: {e}')
        messages.warning(request, "Let's get you set up. Choose your plan below.")
        return redirect('accounts:pricing')


@login_required
@require_POST
def create_checkout_session(request):
    """
    Create a Stripe Checkout session for subscription
    """
    try:
        plan_id = request.POST.get('plan_id')
        plan = get_object_or_404(SubscriptionPlan, id=plan_id, is_active=True)
        checkout_session = _build_checkout_session(request, plan)
        return JsonResponse({
            'sessionId': checkout_session.id,
            'url': checkout_session.url,
            # For the client-side GA4 begin_checkout event. It has to fire
            # client-side: the next page after this is Stripe's, so a queued
            # server event would never reach an abandoned checkout.
            'analytics': {
                'value': float(plan.price),
                'currency': plan.currency,
                'item_id': plan.stripe_price_id or plan.tier,
                'item_name': plan.name,
                'item_category': plan.tier,
                'item_variant': plan.billing_period,
            },
        })

    except AlreadySubscribed:
        # Offer to move the existing subscription instead of opening a second.
        subscription = request.user.subscription
        reason = _switch_blocker(subscription, plan)
        if reason:
            return JsonResponse({'error': reason}, status=400)
        return JsonResponse({'switch': {
            'message': _switch_message(subscription, plan),
            'url': reverse('accounts:change_plan'),
        }}, status=409)
    except Exception as e:
        logger.error(f'Checkout session creation error: {e}')
        return JsonResponse({
            'error': str(e)
        }, status=400)


@login_required
def keep_premium(request):
    """One-click conversion link for trial-ending emails/notifications.

    GET so it works straight from an email button. Picks the Premium plan
    (yearly by default — the plan we want to push; ?period=monthly to override)
    and 302-redirects to Stripe Checkout. On any failure, falls back to the
    pricing page so the user is never dead-ended.
    """
    period = 'monthly' if request.GET.get('period') == 'monthly' else 'yearly'
    plan = (SubscriptionPlan.objects.filter(tier='premium', billing_period=period, is_active=True).first()
            or SubscriptionPlan.objects.filter(tier='premium', is_active=True).order_by('-price').first())
    if not plan:
        messages.info(request, "Choose a plan to keep Premium.")
        return redirect('accounts:pricing')
    try:
        checkout_session = _build_checkout_session(request, plan)
        _queue_plan_checkout(request, plan)
        return redirect(checkout_session.url)
    except AlreadySubscribed:
        messages.info(request, _already_subscribed_message(request.user))
        return redirect('accounts:subscription_management')
    except Exception as e:
        logger.error(f'keep_premium checkout error for user {request.user.id}: {e}')
        messages.warning(request, "Let's get you set up — choose your plan below.")
        return redirect('accounts:pricing')


def winback_eligible(user):
    """Only members who were actually sent the win-back email
    (tasks.send_winback_offers sets winback_sent_at) and aren't on Premium now.
    Without this, anyone logged in who found /accounts/winback/ got 50% off,
    including brand-new members and people already paying.

    A member with a live Stripe subscription that isn't Premium (Supporter, or
    a past_due payment) is also excluded: checkout would open a second one."""
    sub = getattr(user, 'subscription', None)
    if not (sub and sub.winback_sent_at and not sub.is_premium()):
        return False
    if sub.stripe_subscription_id:
        return sub.status in ('canceled', 'expired', 'unpaid')
    return True


@login_required
def winback(request):
    """One-click win-back link from the 50%-off re-engagement email.

    Same as keep_premium but applies the win-back coupon (50% off 3 months),
    for members who were sent that offer (winback_eligible). Anyone else goes
    to the pricing page with a note. Defaults to yearly; ?period=monthly to
    override. Falls back to pricing on any failure so the user is never
    dead-ended.
    """
    if not winback_eligible(request.user):
        sub = getattr(request.user, 'subscription', None)
        if sub and sub.is_premium():
            messages.info(request, "You're already on Premium. Thank you!")
        else:
            messages.info(request, "That offer is for members who were sent it by email. Here are our current plans.")
        return redirect('accounts:pricing')
    period = 'monthly' if request.GET.get('period') == 'monthly' else 'yearly'
    plan = (SubscriptionPlan.objects.filter(tier='premium', billing_period=period, is_active=True).first()
            or SubscriptionPlan.objects.filter(tier='premium', is_active=True).order_by('-price').first())
    if not plan:
        return redirect('accounts:pricing')
    try:
        coupon = _get_winback_coupon()
        checkout_session = _build_checkout_session(request, plan, coupon=coupon)
        _queue_plan_checkout(request, plan)
        return redirect(checkout_session.url)
    except AlreadySubscribed:
        messages.info(request, _already_subscribed_message(request.user))
        return redirect('accounts:subscription_management')
    except Exception as e:
        logger.error(f'winback checkout error for user {request.user.id}: {e}')
        messages.warning(request, "Welcome back — choose your plan to claim your discount.")
        return redirect('accounts:pricing')


@login_required
def payment_success(request):
    """
    Payment success page after Stripe Checkout
    """
    session_id = request.GET.get('session_id')

    if session_id:
        try:
            # Retrieve the session from Stripe
            session = stripe.checkout.Session.retrieve(session_id)

            # The session id arrives in the URL, so it can be shared: only
            # apply it to the account whose Stripe customer paid for it.
            subscription = request.user.subscription
            if (not subscription.stripe_customer_id
                    or session.customer != subscription.stripe_customer_id):
                logger.warning(
                    f'payment_success: session {session_id} does not belong to user {request.user.id}')
                return redirect('accounts:pricing')

            # Get subscription details
            stripe_subscription = stripe.Subscription.retrieve(session.subscription)

            # Update local subscription
            price_id = stripe_subscription['items']['data'][0]['price']['id']

            # Determine tier from SubscriptionPlan by matching Stripe price ID
            plan = None
            try:
                plan = SubscriptionPlan.objects.get(stripe_price_id=price_id, is_active=True)
                subscription.tier = plan.tier
                subscription.billing_period = plan.billing_period
            except SubscriptionPlan.DoesNotExist:
                subscription.tier = 'premium'  # Fallback

            subscription.status = stripe_subscription.status
            subscription.subscription_source = 'stripe'
            subscription.stripe_subscription_id = stripe_subscription.id
            subscription.stripe_price_id = price_id
            period_start, period_end = _subscription_period(stripe_subscription)
            if period_start and period_end:
                subscription.current_period_start = period_start
                subscription.current_period_end = period_end
            subscription.save()

            # GA4 revenue conversion. Without this GA4 reports
            # "Total revenue: 0" no matter how many people subscribe.
            if plan:
                queue_ga_event(
                    request, 'purchase',
                    transaction_id=session_id,
                    value=float(plan.price),
                    currency=plan.currency,
                    items=[{
                        'item_id': plan.stripe_price_id or plan.tier,
                        'item_name': plan.name,
                        'item_category': plan.tier,
                        'item_variant': plan.billing_period,
                        'price': float(plan.price),
                        'quantity': 1,
                    }],
                )

            tier_names = {'premium': 'Premium', 'court': 'Court Compliance',
                          'supporter': 'Supporter'}
            messages.success(
                request,
                f'Payment successful! Welcome to {tier_names.get(subscription.tier, "Premium")}.'
            )

        except Exception as e:
            logger.error(f'Error processing payment success: {e}')
            messages.warning(
                request,
                'Payment completed, but there was an issue updating your subscription. '
                'Please contact support if you don\'t see your benefits.'
            )

    sub = getattr(request.user, 'subscription', None)
    context = {
        'session_id': session_id,
        'tier': getattr(sub, 'tier', 'premium'),
    }
    return render(request, 'accounts/payment_success.html', context)


@login_required
def payment_canceled(request):
    """
    Payment canceled page
    """
    messages.info(request, 'Payment was canceled. You can try again anytime!')
    return render(request, 'accounts/payment_canceled.html')


@csrf_exempt
@require_POST
def stripe_webhook(request):
    """
    Stripe webhook endpoint for handling events
    """
    payload = request.body
    sig_header = request.META.get('HTTP_STRIPE_SIGNATURE')
    webhook_secret = getattr(settings, 'STRIPE_WEBHOOK_SECRET', '')

    if not webhook_secret:
        logger.warning('Stripe webhook secret not configured')
        return HttpResponse(status=400)

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, webhook_secret
        )
    except ValueError:
        # Invalid payload
        logger.error('Invalid webhook payload')
        return HttpResponse(status=400)
    except stripe.error.SignatureVerificationError:
        # Invalid signature
        logger.error('Invalid webhook signature')
        return HttpResponse(status=400)

    # Handle the event
    event_type = event['type']
    event_data = event['data']['object']

    logger.info(f'Received Stripe webhook: {event_type}')

    try:
        if event_type == 'checkout.session.completed':
            handle_checkout_session_completed(event_data)

        elif event_type == 'invoice.paid':
            handle_invoice_paid(event_data)

        elif event_type == 'invoice.payment_failed':
            handle_invoice_payment_failed(event_data)

        elif event_type == 'invoice.payment_action_required':
            handle_payment_action_required(event_data)

        elif event_type == 'charge.refunded':
            handle_charge_refunded(event_data)

        elif event_type == 'charge.dispute.created':
            handle_dispute_created(event_data)

        elif event_type == 'customer.subscription.updated':
            handle_subscription_updated(event_data)

        elif event_type == 'customer.subscription.deleted':
            handle_subscription_deleted(event_data)

        elif event_type == 'customer.subscription.trial_will_end':
            handle_trial_will_end(event_data)

        else:
            logger.info(f'Unhandled Stripe event type: {event_type}')

    except Exception as e:
        logger.error(f'Error handling webhook {event_type}: {e}')
        return HttpResponse(status=500)

    return HttpResponse(status=200)


def _log_not_found(message, metadata):
    """Log a webhook object we couldn't match to a Subscription.

    This Stripe account is shared with other products (InvoiceKits), so Stripe
    sends us their events too. Everything MyRecoveryPal creates carries
    `user_id` metadata; without it the object isn't ours and isn't an error.
    """
    if (metadata or {}).get('user_id'):
        logger.error(message)
    else:
        logger.info(f'{message} (not a MyRecoveryPal object; ignoring)')


def _invoice_metadata(invoice):
    """Subscription metadata on an invoice: Basil nests it under `parent`."""
    details = (invoice.get('parent') or {}).get('subscription_details') \
        or invoice.get('subscription_details') or {}
    return details.get('metadata')


def handle_payment_action_required(invoice):
    """Handle an invoice that needs the customer to authenticate (3D Secure).

    Stripe won't retry until the customer acts, so they lose access silently
    unless we tell them.
    """
    customer_id = invoice.get('customer')
    amount_due = Decimal(str(invoice.get('amount_due', 0))) / 100
    action_url = invoice.get('hosted_invoice_url') or \
        'https://www.myrecoverypal.com/accounts/subscription/'

    try:
        subscription = Subscription.objects.get(stripe_customer_id=customer_id)
    except Subscription.DoesNotExist:
        _log_not_found(f'Subscription not found for customer {customer_id}',
                       _invoice_metadata(invoice))
        return

    logger.warning(f'Payment action required for subscription {subscription.id}')

    user = subscription.user
    body = (
        f'Your bank needs you to confirm your ${amount_due} subscription payment '
        'before it can go through. It only takes a moment, and your Premium '
        'features stay exactly as they are.'
    )
    try:
        send_email(
            subject='Confirm your payment - MyRecoveryPal',
            plain_message=(
                f'Hi {user.first_name or user.username},\n\n{body}\n\n'
                f'Confirm here: {action_url}\n\n'
                'Your recovery journey matters to us,\nThe MyRecoveryPal Team'
            ),
            html_message=_billing_email_html(
                user, 'Confirm Your Payment', body, 'Confirm Payment', action_url
            ),
            recipient_email=user.email,
        )
    except Exception as email_err:
        logger.error(f'Failed to send payment action email: {email_err}')


def _is_one_time_purchase(payment_intent_id):
    """A medallion pack, keepsake, court report or gift paid with this payment."""
    if not payment_intent_id:
        return False
    from .court_models import CourtReportPurchase
    from .gift_models import PremiumGift
    from .medallion_models import KeepsakeOrder, MedallionPackPurchase
    return any(
        model.objects.filter(stripe_payment_intent_id=payment_intent_id).exists()
        for model in (MedallionPackPurchase, KeepsakeOrder, CourtReportPurchase, PremiumGift)
    )


def handle_charge_refunded(charge):
    """Record a refund against the user's transaction history.

    Keyed on the charge so partial-then-full refunds and Stripe's retries
    update one row instead of stacking duplicates.
    """
    from .medallion_pack import revoke_for_refund
    from .keepsakes import refund_keepsake
    if charge.get('refunded') is False and _is_one_time_purchase(charge.get('payment_intent')):
        # A partial refund (a goodwill credit, say) leaves the purchase in place.
        logger.info(f"Partial refund on one-time purchase {charge.get('id')}; purchase kept")
        return
    if revoke_for_refund(charge.get('payment_intent')):
        logger.info(f"Medallion pack refunded: {charge.get('id')}")
        return
    if refund_keepsake(charge.get('payment_intent')):
        logger.info(f"Keepsake refunded: {charge.get('id')}")
        return
    from .court_purchase import refund_court_report
    if refund_court_report(charge.get('payment_intent')):
        logger.info(f"Court single report refunded: {charge.get('id')}")
        return
    from . import gifts
    if gifts.revoke_for_refund(charge.get('payment_intent')):
        logger.info(f"Premium gift refunded: {charge.get('id')}")
        return

    customer_id = charge.get('customer')
    charge_id = charge.get('id')
    amount_refunded = Decimal(str(charge.get('amount_refunded', 0))) / 100
    if not customer_id:
        # A guest charge that isn't one of ours. Looking up customer=None
        # would match every member without a Stripe customer.
        logger.info(f'Refunded charge {charge_id} has no customer; ignoring')
        return

    try:
        subscription = Subscription.objects.get(stripe_customer_id=customer_id)
    except Subscription.DoesNotExist:
        logger.error(f'Subscription not found for refunded charge {charge_id}')
        return

    Transaction.objects.update_or_create(
        transaction_type='refund',
        stripe_charge_id=charge_id,
        defaults={
            'user': subscription.user,
            'subscription': subscription,
            'status': 'refunded',
            'amount': amount_refunded,
            'currency': charge.get('currency', 'usd').upper(),
            'stripe_payment_intent_id': charge.get('payment_intent'),
            'description': f'Refund - {subscription.get_tier_display()}',
        },
    )

    logger.info(f'Refund recorded for subscription {subscription.id}: {charge_id}')


def handle_dispute_created(dispute):
    """Alert a human about a chargeback.

    Disputes have a hard response deadline and cost a fee whichever way they
    go, so this one has to reach a person rather than only the logs.
    """
    dispute_id = dispute.get('id')
    amount = Decimal(str(dispute.get('amount', 0))) / 100
    reason = dispute.get('reason', 'unknown')
    due_by = (dispute.get('evidence_details') or {}).get('due_by')
    due_text = (
        datetime.fromtimestamp(due_by, tz=dt_timezone.utc).strftime('%B %d, %Y')
        if due_by else 'unknown'
    )

    logger.error(
        f'Stripe dispute {dispute_id} opened: ${amount} ({reason}), respond by {due_text}'
    )

    details = (
        f'A payment dispute was opened.\n\n'
        f'Dispute: {dispute_id}\n'
        f'Charge: {dispute.get("charge")}\n'
        f'Amount: ${amount} {dispute.get("currency", "usd").upper()}\n'
        f'Reason: {reason}\n'
        f'Status: {dispute.get("status")}\n'
        f'Evidence due by: {due_text}\n\n'
        'Respond in the Stripe Dashboard: https://dashboard.stripe.com/disputes'
    )

    try:
        send_email(
            subject=f'[Action Required] Stripe dispute {dispute_id} - ${amount}',
            plain_message=details,
            html_message=f'<pre style="font-family:monospace">{escape(details)}</pre>',
            recipient_email=settings.SUPPORT_EMAIL,
        )
    except Exception as email_err:
        logger.error(f'Failed to send dispute alert: {email_err}')



def _subscription_period(stripe_subscription):
    """Return (start, end) datetimes for a subscription's current period.

    Stripe's Basil release (2025-03-31) removed current_period_start/end from
    the subscription and put them on its items, so a subscription carries
    either shape depending on the API version that rendered it — the account
    default for webhook payloads, the SDK's pinned version for API calls.
    Returns (None, None) if neither location has them.
    """
    start = stripe_subscription.get('current_period_start')
    end = stripe_subscription.get('current_period_end')

    if start is None or end is None:
        items = (stripe_subscription.get('items') or {}).get('data') or []
        if items:
            start = start if start is not None else items[0].get('current_period_start')
            end = end if end is not None else items[0].get('current_period_end')

    if start is None or end is None:
        return None, None

    return (
        datetime.fromtimestamp(start, tz=dt_timezone.utc),
        datetime.fromtimestamp(end, tz=dt_timezone.utc),
    )


def handle_checkout_session_completed(session):
    """Handle successful checkout session"""
    from .medallion_pack import PACK_KIND, fulfil_checkout_session
    from . import keepsakes
    kind = (session.get('metadata') or {}).get('kind')
    if kind == PACK_KIND:
        # One-time medallion pack: no Subscription involved (buyer may be anonymous).
        fulfil_checkout_session(session)
        return
    if kind == keepsakes.KEEPSAKE_KIND:
        keepsakes.fulfil_keepsake_session(session)
        return
    from . import court_purchase
    if kind == court_purchase.COURT_REPORT_KIND:
        court_purchase.fulfil_court_report_session(session)
        return
    from . import gifts
    if kind == gifts.GIFT_KIND:
        gifts.fulfil_checkout_session(session)
        return

    customer_id = session.get('customer')
    subscription_id = session.get('subscription')
    if not customer_id:
        # Guest checkout from another product on this Stripe account.
        # Looking up customer=None would match every member without one.
        _log_not_found(f'Checkout session {session.get("id")} has no customer',
                       session.get('metadata'))
        return

    try:
        subscription = Subscription.objects.get(stripe_customer_id=customer_id)

        # Update subscription with Stripe subscription ID
        if subscription_id:
            stripe_subscription = stripe.Subscription.retrieve(subscription_id)
            subscription.stripe_subscription_id = subscription_id
            subscription.status = stripe_subscription.status
            subscription.subscription_source = 'stripe'

            # Set tier from subscription metadata or price ID
            metadata = stripe_subscription.get('metadata', {})
            tier = metadata.get('tier', '')
            price_id = stripe_subscription['items']['data'][0]['price']['id']
            plan = _plan_for_price(price_id)
            if tier in ['premium', 'court', 'supporter']:
                subscription.tier = tier
            else:
                subscription.tier = plan.tier if plan else 'premium'
            subscription.stripe_price_id = price_id
            if plan:
                subscription.billing_period = plan.billing_period

            period_start, period_end = _subscription_period(stripe_subscription)
            if period_start and period_end:
                subscription.current_period_start = period_start
                subscription.current_period_end = period_end
            subscription.save()

            if subscription.tier == 'premium':
                from . import trial_experiment as trial_ab
                if stripe_subscription.status == 'trialing':
                    trial_ab.track(subscription.user, trial_ab.STARTED_TRIAL, {'kind': 'card'})
                trial_ab.track(subscription.user, trial_ab.SUBSCRIBED, {'source': 'stripe'})

        logger.info(f'Checkout completed for subscription {subscription.id}')

    except Subscription.DoesNotExist:
        _log_not_found(f'Subscription not found for customer {customer_id}',
                       session.get('metadata'))


def _invoice_payment_ids(invoice):
    """Return (payment_intent_id, charge_id) for a paid invoice.

    Stripe's Basil release (2025-03-31) removed the invoice's top-level
    `charge` and `payment_intent` and exposes `payments` instead, where each
    entry names either a PaymentIntent or a Charge. Returns None for an id the
    payload doesn't carry.
    """
    payment_intent_id = invoice.get('payment_intent')
    charge_id = invoice.get('charge')

    if not payment_intent_id and not charge_id:
        for entry in (invoice.get('payments') or {}).get('data') or []:
            if entry.get('status', 'paid') != 'paid':
                continue
            payment = entry.get('payment') or {}
            payment_intent_id = payment.get('payment_intent')
            charge_id = payment.get('charge')
            if payment_intent_id or charge_id:
                break

    return payment_intent_id, charge_id


def handle_invoice_paid(invoice):
    """Handle successful invoice payment"""
    customer_id = invoice.get('customer')
    subscription_id = invoice.get('subscription')
    amount_paid = Decimal(str(invoice.get('amount_paid', 0))) / 100  # Convert from cents
    payment_intent_id, charge_id = _invoice_payment_ids(invoice)

    try:
        subscription = Subscription.objects.get(stripe_customer_id=customer_id)

        # Keyed on the invoice: Stripe can deliver the same event twice.
        Transaction.objects.get_or_create(
            transaction_type='subscription',
            status='succeeded',
            stripe_invoice_id=invoice.get('id'),
            defaults={
                'user': subscription.user,
                'subscription': subscription,
                'amount': amount_paid,
                'currency': invoice.get('currency', 'usd').upper(),
                'stripe_payment_intent_id': payment_intent_id,
                'stripe_charge_id': charge_id,
                'description': f'Subscription payment - {subscription.get_tier_display()}',
            },
        )

        # The $0 invoice that opens a card trial doesn't end the trial.
        if not (amount_paid == 0 and subscription.status == 'trialing'):
            subscription.status = 'active'
            subscription.save()

        if amount_paid > 0 and subscription.tier in ('premium', 'court'):
            from . import trial_experiment as trial_ab
            trial_ab.track(subscription.user, trial_ab.CONVERTED_PAID, {'amount': str(amount_paid)})

        logger.info(f'Invoice paid for subscription {subscription.id}')

    except Subscription.DoesNotExist:
        _log_not_found(f'Subscription not found for customer {customer_id}',
                       _invoice_metadata(invoice))


def handle_invoice_payment_failed(invoice):
    """Handle failed invoice payment"""
    customer_id = invoice.get('customer')
    amount_due = Decimal(str(invoice.get('amount_due', 0))) / 100

    try:
        subscription = Subscription.objects.get(stripe_customer_id=customer_id)

        # Create failed transaction record
        Transaction.objects.create(
            user=subscription.user,
            subscription=subscription,
            transaction_type='subscription',
            status='failed',
            amount=amount_due,
            currency=invoice.get('currency', 'usd').upper(),
            stripe_invoice_id=invoice.get('id'),
            description=f'Failed subscription payment - {subscription.get_tier_display()}',
            failure_reason=invoice.get('last_payment_error', {}).get('message', 'Payment failed'),
        )

        # Update subscription status
        subscription.status = 'past_due'
        subscription.save()

        logger.warning(f'Payment failed for subscription {subscription.id}')

        # Notify user of payment failure
        try:
            user = subscription.user
            send_email(
                subject='Action Required: Payment Failed - MyRecoveryPal',
                plain_message=(
                    f'Hi {user.first_name or user.username},\n\n'
                    'We were unable to process your subscription payment. '
                    'Please update your payment method to continue enjoying Premium features.\n\n'
                    'Visit https://www.myrecoverypal.com/accounts/subscription/ to update your payment info.\n\n'
                    'Your recovery journey matters to us,\nThe MyRecoveryPal Team'
                ),
                html_message=_billing_email_html(
                    user,
                    'Payment Failed',
                    'We were unable to process your subscription payment. '
                    'Please update your payment method to continue enjoying Premium features.',
                    'Update Payment Method',
                    'https://www.myrecoverypal.com/accounts/subscription/'
                ),
                recipient_email=user.email,
            )
        except Exception as email_err:
            logger.error(f'Failed to send payment failure email: {email_err}')

    except Subscription.DoesNotExist:
        _log_not_found(f'Subscription not found for customer {customer_id}',
                       _invoice_metadata(invoice))


def handle_subscription_updated(stripe_subscription):
    """Handle subscription updates"""
    subscription_id = stripe_subscription.get('id')

    try:
        subscription = Subscription.objects.get(stripe_subscription_id=subscription_id)

        # Update subscription details
        subscription.status = stripe_subscription.get('status')
        # Follow a price change (a plan switch) to the matching tier.
        items = (stripe_subscription.get('items') or {}).get('data') or []
        price_id = (items[0].get('price') or {}).get('id') if items else None
        plan = _plan_for_price(price_id)
        if plan and subscription.status in ('active', 'trialing', 'past_due'):
            subscription.tier = plan.tier
            subscription.billing_period = plan.billing_period
            subscription.stripe_price_id = price_id
        period_start, period_end = _subscription_period(stripe_subscription)
        if period_start and period_end:
            subscription.current_period_start = period_start
            subscription.current_period_end = period_end
        else:
            logger.warning(
                f'No billing period on subscription webhook payload: {subscription_id}'
            )

        # Check if subscription was canceled
        if stripe_subscription.get('cancel_at_period_end') or stripe_subscription.get('cancel_at'):
            subscription.canceled_at = timezone.now()
        elif subscription.status in ('active', 'trialing', 'past_due'):
            # Renewed in the Customer Portal: no cancellation is pending now.
            subscription.canceled_at = None

        subscription.save()

        logger.info(f'Subscription updated: {subscription.id}')

    except Subscription.DoesNotExist:
        _log_not_found(f'Subscription not found: {subscription_id}',
                       stripe_subscription.get('metadata'))


def handle_subscription_deleted(stripe_subscription):
    """Handle subscription cancellation"""
    subscription_id = stripe_subscription.get('id')

    try:
        subscription = Subscription.objects.get(stripe_subscription_id=subscription_id)

        # Name the plan that ended before dropping to free.
        plan_name = subscription.get_tier_display() if subscription.tier != 'free' else 'Premium'

        # Downgrade to free tier
        subscription.tier = 'free'
        subscription.status = 'canceled'
        subscription.canceled_at = timezone.now()
        subscription.save()

        logger.info(f'Subscription canceled: {subscription.id}')

        # Notify user of cancellation
        try:
            user = subscription.user
            ended = (f'Your {plan_name} subscription has ended. You still have full access to our '
                     'free features including the social feed, groups, and daily check-ins.')
            send_email(
                subject=f'Your {plan_name} Subscription Has Ended - MyRecoveryPal',
                plain_message=(
                    f'Hi {user.first_name or user.username},\n\n'
                    f'{ended}\n\n'
                    'If you\'d like to resubscribe, visit https://www.myrecoverypal.com/accounts/pricing/\n\n'
                    'Your recovery journey continues,\nThe MyRecoveryPal Team'
                ),
                html_message=_billing_email_html(
                    user,
                    'Subscription Ended',
                    ended,
                    f'Resubscribe to {plan_name}',
                    'https://www.myrecoverypal.com/accounts/pricing/'
                ),
                recipient_email=user.email,
            )
        except Exception as email_err:
            logger.error(f'Failed to send cancellation email: {email_err}')

    except Subscription.DoesNotExist:
        _log_not_found(f'Subscription not found: {subscription_id}',
                       stripe_subscription.get('metadata'))


def handle_trial_will_end(stripe_subscription):
    """Handle trial ending soon notification"""
    subscription_id = stripe_subscription.get('id')

    try:
        subscription = Subscription.objects.get(stripe_subscription_id=subscription_id)

        logger.info(f'Trial ending soon for subscription {subscription.id}')

        # Notify user that trial is ending in 3 days
        try:
            user = subscription.user
            send_email(
                subject='Your Free Trial Ends Soon - MyRecoveryPal',
                plain_message=(
                    f'Hi {user.first_name or user.username},\n\n'
                    'Your free trial of MyRecoveryPal Premium ends in 3 days. '
                    'After that, your card on file will be charged.\n\n'
                    'To keep Premium: No action needed - your subscription continues automatically.\n'
                    'To cancel: Visit https://www.myrecoverypal.com/accounts/subscription/\n\n'
                    'Thank you for being part of the recovery community,\nThe MyRecoveryPal Team'
                ),
                html_message=_billing_email_html(
                    user,
                    'Your Trial Ends in 3 Days',
                    'Your free trial of MyRecoveryPal Premium ends in 3 days. '
                    'After that, your card on file will be charged automatically. '
                    'No action needed to keep Premium &mdash; or manage your subscription below.',
                    'Manage Subscription',
                    'https://www.myrecoverypal.com/accounts/subscription/'
                ),
                recipient_email=user.email,
            )
        except Exception as email_err:
            logger.error(f'Failed to send trial ending email: {email_err}')

    except Subscription.DoesNotExist:
        _log_not_found(f'Subscription not found: {subscription_id}',
                       stripe_subscription.get('metadata'))


@login_required
def subscription_management(request):
    """
    Subscription management page
    View current subscription, billing history, manage payment methods
    """
    subscription = None
    transactions = []
    invoices = []

    if hasattr(request.user, 'subscription'):
        subscription = request.user.subscription
        transactions = Transaction.objects.filter(
            user=request.user,
            status='succeeded'
        )[:10]
        invoices = Invoice.objects.filter(user=request.user)[:10]

    context = {
        'subscription': subscription,
        'transactions': transactions,
        'invoices': invoices,
    }
    return render(request, 'accounts/subscription_management.html', context)


@login_required
@require_POST
def cancel_subscription(request):
    """
    Cancel user's subscription
    """
    try:
        subscription = request.user.subscription

        if not subscription.stripe_subscription_id:
            messages.error(request, 'No active subscription found.')
            return redirect('accounts:subscription_management')

        # Cancel at period end (don't cancel immediately)
        stripe.Subscription.modify(
            subscription.stripe_subscription_id,
            cancel_at_period_end=True
        )

        subscription.canceled_at = timezone.now()
        subscription.save()

        # Stripe has already accepted the cancellation by this point, so a
        # missing period end must not turn success into an error message.
        if subscription.current_period_end:
            access_until = subscription.current_period_end.strftime("%B %d, %Y")
            detail = f'You\'ll continue to have access until {access_until}.'
        else:
            detail = 'You\'ll continue to have access until the end of your billing period.'

        messages.success(
            request,
            f'Your subscription has been scheduled for cancellation. {detail}'
        )

    except Exception as e:
        logger.error(f'Error canceling subscription: {e}')
        messages.error(request, 'There was an error canceling your subscription. Please try again.')

    return redirect('accounts:subscription_management')


@login_required
@require_POST
def reactivate_subscription(request):
    """
    Reactivate a canceled subscription
    """
    try:
        subscription = request.user.subscription

        if not subscription.stripe_subscription_id:
            messages.error(request, 'No subscription found.')
            return redirect('accounts:subscription_management')

        # Reactivate by removing cancel_at_period_end
        stripe.Subscription.modify(
            subscription.stripe_subscription_id,
            cancel_at_period_end=False
        )

        subscription.canceled_at = None
        subscription.save()

        messages.success(request, 'Your subscription has been reactivated!')

    except Exception as e:
        logger.error(f'Error reactivating subscription: {e}')
        messages.error(request, 'There was an error reactivating your subscription. Please try again.')

    return redirect('accounts:subscription_management')


@login_required
@require_POST
def change_plan(request):
    """Move the member's Stripe subscription to another plan (Premium -> Court,
    monthly -> yearly, ...). The Customer Portal can't switch plans and a new
    checkout would bill twice, so the pricing page sends members here.

    The prorated difference is invoiced now, and with pending_if_incomplete
    Stripe only applies the change if that payment succeeds.
    """
    plan = get_object_or_404(SubscriptionPlan, id=request.POST.get('plan_id'), is_active=True)
    subscription = getattr(request.user, 'subscription', None)
    reason = _switch_blocker(subscription, plan) if subscription else 'No plan found.'
    if reason:
        return JsonResponse({'error': reason}, status=400)

    unchanged = "We couldn't change your plan, and nothing was charged. Please try again."
    try:
        stripe_subscription = stripe.Subscription.retrieve(subscription.stripe_subscription_id)
        item = stripe_subscription['items']['data'][0]
        if item['price']['id'] == plan.stripe_price_id:
            return JsonResponse({'error': "You're already on this plan."}, status=400)
        if stripe_subscription.status not in ('active', 'trialing'):
            return JsonResponse({'error': _switch_blocker(subscription, plan) or unchanged}, status=400)
        # Win-back and founding coupons sit on the subscription, so a switch
        # would carry them to a plan they weren't offered for (half-price Court).
        if stripe_subscription.get('discount') or stripe_subscription.get('discounts'):
            return JsonResponse({'error': (
                'Your plan has a discount that only applies to it, so it can\'t be switched '
                f'here. Email {settings.SUPPORT_EMAIL} and we\'ll move you over.')}, status=400)
        params = dict(
            items=[{'id': item['id'], 'price': plan.stripe_price_id}],
            proration_behavior='always_invoice',
            payment_behavior='pending_if_incomplete',
        )
        if _ends_trial(stripe_subscription.status, plan):
            params['trial_end'] = 'now'
        updated = stripe.Subscription.modify(subscription.stripe_subscription_id, **params)
    except stripe.error.StripeError as e:
        logger.error(f'Plan change failed for user {request.user.id}: {e}')
        return JsonResponse({'error': unchanged}, status=400)

    if updated.get('pending_update'):
        return JsonResponse({'error': (
            "Your bank didn't approve the charge, so your plan wasn't changed. Update your "
            "card under Manage Subscription and try again.")}, status=402)

    # Pending updates can't carry metadata, so the tags follow separately.
    try:
        stripe.Subscription.modify(subscription.stripe_subscription_id, metadata={
            'user_id': str(request.user.id), 'plan_id': str(plan.id), 'tier': plan.tier})
    except stripe.error.StripeError as e:
        logger.error(f'Plan change metadata update failed for user {request.user.id}: {e}')

    subscription.tier = plan.tier
    subscription.billing_period = plan.billing_period
    subscription.stripe_price_id = plan.stripe_price_id
    subscription.subscription_source = 'stripe'
    subscription.status = updated.status
    period_start, period_end = _subscription_period(updated)
    if period_start and period_end:
        subscription.current_period_start = period_start
        subscription.current_period_end = period_end
    subscription.save()
    logger.info(f'User {request.user.id} switched to plan {plan.id}')
    messages.success(request, f"You're now on {plan.name}.")
    return JsonResponse({'redirect': reverse('accounts:subscription_management')})


def _fetch_revenuecat_subscriber(app_user_id):
    """Return RevenueCat's `subscriber` object for an app user id, or None if
    RevenueCat could not be reached."""
    import requests
    from urllib.parse import quote
    api_key = (getattr(settings, 'REVENUECAT_SECRET_API_KEY', '')
               or settings.REVENUECAT_IOS_API_KEY)
    try:
        resp = requests.get(
            f'https://api.revenuecat.com/v1/subscribers/{quote(app_user_id, safe="")}',
            headers={'Authorization': f'Bearer {api_key}'},
            timeout=10,
        )
        resp.raise_for_status()
        return resp.json()['subscriber']
    except (requests.exceptions.RequestException, ValueError, KeyError) as e:
        logger.error(f'RevenueCat verification failed: {e}')
        return None


@login_required
@require_POST
def ios_subscription_sync(request):
    """
    Sync iOS in-app purchase subscription state from RevenueCat.
    Called by capacitor-iap.js after purchase/restore.

    The client only tells us *which* RevenueCat customer it is; whether that
    customer holds the premium entitlement, for which product and until when,
    is read from RevenueCat server-side. Nothing in the request body can
    grant a tier on its own.
    """
    from dateutil.parser import parse as parse_date

    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, ValueError):
        return JsonResponse({'error': 'Invalid JSON'}, status=400)

    is_premium = bool(data.get('is_premium', False))
    app_user_id = data.get('app_user_id')

    # Get or create subscription record
    subscription, created = Subscription.objects.get_or_create(
        user=request.user,
        defaults={'tier': 'free', 'status': 'active'}
    )

    # Only update if this is an Apple-sourced subscription.
    # Don't overwrite ANY active paid Stripe subscription — including
    # supporter, which is_premium() does not cover.
    if (subscription.subscription_source == 'stripe'
            and subscription.tier != 'free' and subscription.is_active()):
        logger.info(f'Skipping iOS sync for user {request.user.id} — active Stripe subscription')
        return JsonResponse({'status': 'skipped', 'reason': 'active_stripe_subscription'})

    if is_premium:
        if not app_user_id or not isinstance(app_user_id, str):
            return JsonResponse({'error': 'app_user_id required'}, status=400)

        subscriber = _fetch_revenuecat_subscriber(app_user_id)
        if subscriber is None:
            # Couldn't verify — leave the subscription untouched so the app
            # can retry (Restore Purchases).
            return JsonResponse({'error': 'verification_unavailable'}, status=503)

        entitlement = (subscriber.get('entitlements') or {}).get('premium')
        expires = None
        if entitlement and entitlement.get('expires_date'):
            expires = parse_date(entitlement['expires_date'])
        is_premium = bool(entitlement) and (expires is None or expires > timezone.now())

    if is_premium:
        rc_id = subscriber.get('original_app_user_id') or app_user_id
        if Subscription.objects.filter(
                revenuecat_app_user_id=rc_id, subscription_source='apple',
        ).exclude(user=request.user).exclude(tier='free').exists():
            logger.warning(f'iOS sync rejected for user {request.user.id} — purchase already linked to another account')
            return JsonResponse({'error': 'purchase_linked_to_another_account'}, status=409)

        # Derive tier from the purchased product rather than assuming
        # premium — only premium is sold via IAP today, but a future court/
        # supporter product must not silently grant the wrong tier.
        product_id = entitlement.get('product_identifier') or ''
        tier = 'premium'
        if 'court' in product_id:
            tier = 'court'
        elif 'supporter' in product_id:
            tier = 'supporter'
        subscription.tier = tier
        subscription.status = 'active'
        subscription.subscription_source = 'apple'
        subscription.revenuecat_app_user_id = rc_id
        if expires:
            subscription.current_period_end = expires
        subscription.save()
        if tier == 'premium':
            from . import trial_experiment as trial_ab
            trial_ab.track(request.user, trial_ab.SUBSCRIBED, {'source': 'apple'})
        logger.info(f'iOS subscription activated for user {request.user.id}')
    else:
        # Only downgrade if the subscription was Apple-sourced
        if subscription.subscription_source == 'apple':
            subscription.tier = 'free'
            subscription.status = 'canceled'
            subscription.save()
            logger.info(f'iOS subscription expired for user {request.user.id}')

    return JsonResponse({'status': 'ok', 'is_premium': is_premium})


@login_required
def create_customer_portal_session(request):
    """
    Create Stripe Customer Portal session for managing payment methods
    """
    try:
        subscription = request.user.subscription

        if not subscription.stripe_customer_id:
            messages.error(request, 'No customer account found.')
            return redirect('accounts:subscription_management')

        # Create portal session
        portal_session = stripe.billing_portal.Session.create(
            customer=subscription.stripe_customer_id,
            return_url=request.build_absolute_uri(
                reverse('accounts:subscription_management')
            ),
        )

        return redirect(portal_session.url)

    except Exception as e:
        logger.error(f'Error creating portal session: {e}')
        messages.error(request, 'There was an error accessing the billing portal. Please try again.')
        return redirect('accounts:subscription_management')


def _billing_email_html(user, heading, body_text, cta_label, cta_url):
    """Generate a simple branded HTML email for billing notifications."""
    name = user.first_name or user.username
    return f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"></head>
<body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;line-height:1.6;color:#333;max-width:600px;margin:0 auto;padding:20px;background:#f4f4f4;">
<div style="background:white;border-radius:15px;padding:40px;box-shadow:0 2px 10px rgba(0,0,0,0.1);">
  <div style="text-align:center;margin-bottom:30px;">
    <span style="font-size:32px;font-weight:700;background:linear-gradient(135deg,#1e4d8b 0%,#4db8e8 60%,#52b788 100%);-webkit-background-clip:text;-webkit-text-fill-color:transparent;">MyRecoveryPal</span>
  </div>
  <h2 style="color:#1e4d8b;margin:0 0 15px;">{heading}</h2>
  <p>Hi {name},</p>
  <p>{body_text}</p>
  <div style="text-align:center;margin:30px 0;">
    <a href="{cta_url}" style="display:inline-block;background:linear-gradient(135deg,#1e4d8b,#4db8e8);color:white;padding:12px 30px;border-radius:25px;text-decoration:none;font-weight:600;">{cta_label}</a>
  </div>
  <p style="color:#666;font-size:14px;">Your recovery journey matters to us.<br>The MyRecoveryPal Team</p>
</div>
</body></html>'''
