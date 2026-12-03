"""Fixes from the 2026-12-03 payment audit (Stripe + RevenueCat)."""
import json
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts import payment_views
from apps.accounts.court_models import CourtReportPurchase
from apps.accounts.payment_models import (
    Promo, Subscription, SubscriptionPlan, Transaction,
)
from apps.accounts.payment_views import (
    handle_charge_refunded,
    handle_checkout_session_completed,
    handle_invoice_paid,
    handle_subscription_updated,
)
from apps.accounts.promo_service import apply_promo_to_user

User = get_user_model()

_SETTINGS = dict(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)


def _user(name):
    return User.objects.create_user(username=name, email=f'{name}@example.com', password='pw-12345')


class CustomerlessWebhookTest(TestCase):
    """Every member has a Subscription with no Stripe customer, so a lookup by
    customer=None matched them all and raised, and Stripe retried for days."""

    def setUp(self):
        _user('a')
        _user('b')

    def test_guest_checkout_session_without_our_kind_is_ignored(self):
        handle_checkout_session_completed(
            {'id': 'cs_foreign', 'customer': None, 'payment_status': 'paid', 'metadata': {}})

    def test_guest_charge_refund_is_ignored(self):
        handle_charge_refunded({'id': 'ch_x', 'customer': None, 'payment_intent': 'pi_unknown',
                                'amount_refunded': 500})
        self.assertFalse(Transaction.objects.exists())


class InvoicePaidTest(TestCase):
    def setUp(self):
        self.user = _user('payer')
        sub = self.user.subscription
        sub.stripe_customer_id = 'cus_pay'
        sub.stripe_subscription_id = 'sub_pay'
        sub.tier = 'premium'
        sub.status = 'trialing'
        sub.save()

    def _invoice(self, amount):
        return {'id': 'in_1', 'customer': 'cus_pay', 'amount_paid': amount, 'currency': 'usd'}

    def test_redelivered_invoice_is_recorded_once(self):
        handle_invoice_paid(self._invoice(999))
        handle_invoice_paid(self._invoice(999))
        self.assertEqual(Transaction.objects.filter(stripe_invoice_id='in_1').count(), 1)

    def test_zero_dollar_trial_invoice_keeps_trialing(self):
        handle_invoice_paid(self._invoice(0))
        self.user.subscription.refresh_from_db()
        self.assertEqual(self.user.subscription.status, 'trialing')

    def test_real_payment_marks_active(self):
        handle_invoice_paid(self._invoice(999))
        self.user.subscription.refresh_from_db()
        self.assertEqual(self.user.subscription.status, 'active')


class SubscriptionUpdatedCancelTest(TestCase):
    def test_renewing_in_the_portal_clears_the_pending_cancellation(self):
        user = _user('renewer')
        sub = user.subscription
        sub.stripe_subscription_id = 'sub_r'
        sub.tier = 'premium'
        sub.status = 'active'
        sub.canceled_at = timezone.now()
        sub.save()
        handle_subscription_updated({'id': 'sub_r', 'status': 'active',
                                     'cancel_at_period_end': False, 'cancel_at': None})
        sub.refresh_from_db()
        self.assertIsNone(sub.canceled_at)


@override_settings(**_SETTINGS)
class SecondSubscriptionGuardTest(TestCase):
    """A member already paying must not be sent to a checkout that opens a
    second subscription and bills them twice (e.g. Premium -> Court button)."""

    def setUp(self):
        self.user = _user('subscriber')
        sub = self.user.subscription
        sub.stripe_customer_id = 'cus_live'
        sub.stripe_subscription_id = 'sub_live'
        sub.tier = 'premium'
        sub.status = 'active'
        sub.save()
        self.plan, _ = SubscriptionPlan.objects.update_or_create(
            tier='court', billing_period='monthly',
            defaults=dict(name='Court', price='29.99', stripe_price_id='price_court_test', is_active=True))
        self.client.force_login(self.user)

    def test_pricing_checkout_refuses_without_calling_stripe(self):
        with patch.object(payment_views, 'stripe') as mock_stripe:
            resp = self.client.post(reverse('accounts:create_checkout_session'),
                                    {'plan_id': self.plan.id})
        # Offered a switch of the existing subscription, never a second checkout.
        self.assertEqual(resp.status_code, 409)
        self.assertIn('switch', resp.json())
        mock_stripe.checkout.Session.create.assert_not_called()

    def test_keep_premium_link_goes_to_subscription_page(self):
        SubscriptionPlan.objects.update_or_create(
            tier='premium', billing_period='yearly',
            defaults=dict(name='Premium', price='59.99', stripe_price_id='price_prem_test', is_active=True))
        with patch.object(payment_views, 'stripe') as mock_stripe:
            resp = self.client.get(reverse('accounts:keep_premium'))
        self.assertRedirects(resp, reverse('accounts:subscription_management'),
                             fetch_redirect_response=False)
        mock_stripe.checkout.Session.create.assert_not_called()

    def test_active_apple_subscriber_is_refused_too(self):
        sub = self.user.subscription
        sub.stripe_subscription_id = None
        sub.subscription_source = 'apple'
        sub.save()
        with patch.object(payment_views, 'stripe') as mock_stripe:
            resp = self.client.post(reverse('accounts:create_checkout_session'),
                                    {'plan_id': self.plan.id})
        self.assertEqual(resp.status_code, 400)
        mock_stripe.checkout.Session.create.assert_not_called()

    def test_ended_stripe_subscription_may_check_out_again(self):
        sub = self.user.subscription
        sub.status = 'canceled'
        sub.tier = 'free'
        sub.save()
        with patch.object(payment_views, 'stripe') as mock_stripe:
            mock_stripe.checkout.Session.create.return_value = MagicMock(id='cs', url='https://x')
            resp = self.client.post(reverse('accounts:create_checkout_session'),
                                    {'plan_id': self.plan.id})
        self.assertEqual(resp.status_code, 200)


@override_settings(**_SETTINGS)
class PaymentSuccessSourceTest(TestCase):
    def test_success_page_marks_the_plan_as_stripe_billed(self):
        user = _user('giftee')
        sub = user.subscription
        sub.stripe_customer_id = 'cus_g'
        sub.subscription_source = 'gift'
        sub.save()
        self.client.force_login(user)
        session = MagicMock(customer='cus_g', subscription='sub_g')
        stripe_sub = {'items': {'data': [{'price': {'id': 'price_none'}}]}}
        stripe_sub_obj = MagicMock(status='active', id='sub_g')
        stripe_sub_obj.__getitem__.side_effect = stripe_sub.__getitem__
        stripe_sub_obj.get.side_effect = lambda k, d=None: d
        with patch.object(payment_views.stripe.checkout.Session, 'retrieve', return_value=session), \
                patch.object(payment_views.stripe.Subscription, 'retrieve', return_value=stripe_sub_obj):
            self.client.get(reverse('accounts:payment_success') + '?session_id=cs_g')
        sub.refresh_from_db()
        self.assertEqual(sub.subscription_source, 'stripe')
        self.assertEqual(sub.stripe_subscription_id, 'sub_g')


class PromoLiveSubscriptionTest(TestCase):
    def test_promo_does_not_touch_a_live_stripe_subscription(self):
        promo, _ = Promo.objects.get_or_create(code='AUDIT30', defaults={'trial_days': 30, 'active': True})
        user = _user('supporter')
        sub = user.subscription
        sub.stripe_subscription_id = 'sub_sup'
        sub.tier = 'supporter'
        sub.status = 'active'
        sub.trial_end = None
        sub.save()
        applied, _ = apply_promo_to_user(user, promo.code)
        self.assertFalse(applied)
        sub.refresh_from_db()
        self.assertEqual(sub.tier, 'supporter')


class AppleResyncTaskTest(TestCase):
    """Apple renewals and cancellations happen in the App Store; only the app
    used to tell us, so a lapsed subscription stayed Premium forever."""

    FETCH = 'apps.accounts.payment_views._fetch_revenuecat_subscriber'

    def setUp(self):
        self.user = _user('apple')
        sub = self.user.subscription
        sub.tier = 'premium'
        sub.status = 'active'
        sub.subscription_source = 'apple'
        sub.revenuecat_app_user_id = '$RCAnonymousID:abc'
        sub.current_period_end = timezone.now() - timedelta(days=1)
        sub.save()

    def _run(self, subscriber):
        from apps.accounts.tasks import resync_apple_subscriptions
        with patch(self.FETCH, return_value=subscriber):
            resync_apple_subscriptions()
        sub = Subscription.objects.get(user=self.user)
        return sub

    def test_lapsed_subscription_drops_to_free(self):
        sub = self._run({'entitlements': {'premium': {'expires_date': '2020-01-01T00:00:00Z'}}})
        self.assertEqual(sub.tier, 'free')
        self.assertFalse(sub.is_premium())

    def test_renewed_subscription_gets_the_new_period_end(self):
        future = (timezone.now() + timedelta(days=30)).strftime('%Y-%m-%dT%H:%M:%SZ')
        sub = self._run({'entitlements': {'premium': {'expires_date': future}}})
        self.assertEqual(sub.tier, 'premium')
        self.assertEqual(sub.current_period_end.strftime('%Y-%m-%dT%H:%M:%SZ'), future)

    def test_revenuecat_outage_changes_nothing(self):
        sub = self._run(None)
        self.assertEqual(sub.tier, 'premium')

    def test_current_subscriptions_are_not_checked(self):
        Subscription.objects.filter(user=self.user).update(
            current_period_end=timezone.now() + timedelta(days=5))
        from apps.accounts.tasks import resync_apple_subscriptions
        with patch(self.FETCH) as fetch:
            resync_apple_subscriptions()
        fetch.assert_not_called()


@override_settings(**_SETTINGS)
class CourtReportSuccessFailureTest(TestCase):
    def test_report_render_failure_after_payment_is_not_a_500(self):
        user = _user('court')
        CourtReportPurchase.objects.create(
            user=user, period_start=date(2026, 11, 1), period_end=date(2026, 11, 30),
            amount_cents=999, stripe_session_id='cs_court')
        self.client.force_login(user)
        with patch('apps.accounts.court_views.stripe.checkout.Session.retrieve',
                   return_value={'id': 'cs_court'}), \
                patch('apps.accounts.court_purchase.fulfil_court_report_session',
                      side_effect=OSError('cannot load library')):
            resp = self.client.get(reverse('accounts:court_report_success') + '?session_id=cs_court')
        self.assertEqual(resp.status_code, 302)
