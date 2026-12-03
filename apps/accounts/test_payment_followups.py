"""Payment audit follow-ups (2026-12-03): plan switching, ended-plan email,
partial refunds, RevenueCat secret key."""
from datetime import date
from unittest.mock import patch

import stripe
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts import payment_views
from apps.accounts.court_models import CourtReportPurchase
from apps.accounts.payment_models import SubscriptionPlan
from apps.accounts.payment_views import (
    handle_charge_refunded,
    handle_checkout_session_completed,
    handle_subscription_deleted,
    handle_subscription_updated,
)

User = get_user_model()
_SETTINGS = dict(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)


class Obj(dict):
    """dict + attribute access, like a StripeObject."""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc


def _plan(tier, period, price, price_id):
    plan, _ = SubscriptionPlan.objects.update_or_create(
        tier=tier, billing_period=period,
        defaults=dict(name=f'{tier} {period}', price=price, stripe_price_id=price_id, is_active=True))
    return plan


def _stripe_sub(price_id, status='active', pending=None):
    return Obj(id='sub_live', status=status, pending_update=pending,
               items=Obj(data=[Obj(id='si_1', price=Obj(id=price_id),
                                   current_period_start=1796000000,
                                   current_period_end=1798600000)]))


class PlanSwitchSetup(TestCase):
    def setUp(self):
        self.premium_monthly = _plan('premium', 'monthly', '9.99', 'price_pm')
        self.premium_yearly = _plan('premium', 'yearly', '59.99', 'price_py')
        self.court = _plan('court', 'monthly', '29.99', 'price_cm')
        self.user = User.objects.create_user(username='member', email='m@example.com', password='pw-1234567')
        sub = self.user.subscription
        sub.stripe_customer_id = 'cus_live'
        sub.stripe_subscription_id = 'sub_live'
        sub.subscription_source = 'stripe'
        sub.tier = 'premium'
        sub.billing_period = 'monthly'
        sub.status = 'active'
        sub.trial_end = None
        sub.save()
        self.client.force_login(self.user)

    def _set(self, **fields):
        sub = self.user.subscription
        for k, v in fields.items():
            setattr(sub, k, v)
        sub.save()

    def _checkout(self, plan):
        return self.client.post(reverse('accounts:create_checkout_session'), {'plan_id': plan.id})

    def _switch(self, plan, current_price='price_pm', status='active', modified=None, modify_error=None):
        with patch.object(payment_views.stripe.Subscription, 'retrieve',
                          return_value=_stripe_sub(current_price, status)), \
                patch.object(payment_views.stripe.Subscription, 'modify',
                             side_effect=modify_error,
                             return_value=modified or _stripe_sub(plan.stripe_price_id)) as modify:
            resp = self.client.post(reverse('accounts:change_plan'), {'plan_id': plan.id})
        self.user.subscription.refresh_from_db()
        return resp, modify


@override_settings(**_SETTINGS)
class OfferSwitchTest(PlanSwitchSetup):
    def test_checkout_offers_a_switch_instead_of_a_second_subscription(self):
        with patch.object(payment_views.stripe.checkout.Session, 'create') as create:
            resp = self._checkout(self.court)
        self.assertEqual(resp.status_code, 409)
        body = resp.json()['switch']
        self.assertEqual(body['url'], reverse('accounts:change_plan'))
        self.assertIn(self.court.name, body['message'])
        create.assert_not_called()

    def test_trial_member_is_told_the_trial_ends(self):
        self._set(status='trialing')
        resp = self._checkout(self.court)
        self.assertIn('trial', resp.json()['switch']['message'])

    def test_apple_member_is_sent_to_apple(self):
        self._set(stripe_subscription_id=None, subscription_source='apple')
        resp = self._checkout(self.court)
        self.assertEqual(resp.status_code, 400)
        self.assertIn('Apple', resp.json()['error'])

    def test_past_due_member_must_fix_payment_first(self):
        self._set(status='past_due')
        resp = self._checkout(self.court)
        self.assertEqual(resp.status_code, 400)
        self.assertIn('payment', resp.json()['error'])


@override_settings(**_SETTINGS)
class ChangePlanTest(PlanSwitchSetup):
    def test_switch_updates_stripe_and_the_member(self):
        resp, modify = self._switch(self.court)
        self.assertEqual(resp.json()['redirect'], reverse('accounts:subscription_management'))
        first = modify.call_args_list[0]
        self.assertEqual(first.args[0], 'sub_live')
        self.assertEqual(first.kwargs['items'], [{'id': 'si_1', 'price': 'price_cm'}])
        self.assertEqual(first.kwargs['proration_behavior'], 'always_invoice')
        self.assertEqual(first.kwargs['payment_behavior'], 'pending_if_incomplete')
        self.assertNotIn('trial_end', first.kwargs)
        # Tags are updated separately: pending updates can't carry metadata.
        self.assertEqual(modify.call_args_list[1].kwargs['metadata']['tier'], 'court')
        sub = self.user.subscription
        self.assertEqual((sub.tier, sub.billing_period, sub.stripe_price_id), ('court', 'monthly', 'price_cm'))
        self.assertTrue(sub.is_court())

    def test_leaving_a_premium_trial_for_court_ends_the_trial(self):
        _, modify = self._switch(self.court, status='trialing')
        self.assertEqual(modify.call_args_list[0].kwargs['trial_end'], 'now')

    def test_monthly_to_yearly_premium_keeps_the_trial(self):
        _, modify = self._switch(self.premium_yearly, status='trialing')
        self.assertNotIn('trial_end', modify.call_args_list[0].kwargs)
        self.assertEqual(self.user.subscription.billing_period, 'yearly')

    def test_declined_payment_leaves_the_plan_alone(self):
        resp, _ = self._switch(self.court, modified=_stripe_sub('price_pm', pending={'expires_at': 1}))
        self.assertEqual(resp.status_code, 402)
        self.assertEqual(self.user.subscription.tier, 'premium')

    def test_discounted_subscription_cannot_carry_its_coupon_to_another_plan(self):
        current = _stripe_sub('price_pm')
        current['discount'] = {'coupon': {'id': 'winback50_3mo'}}
        with patch.object(payment_views.stripe.Subscription, 'retrieve', return_value=current), \
                patch.object(payment_views.stripe.Subscription, 'modify') as modify:
            resp = self.client.post(reverse('accounts:change_plan'), {'plan_id': self.court.id})
        self.assertEqual(resp.status_code, 400)
        self.assertIn('discount', resp.json()['error'])
        modify.assert_not_called()

    def test_same_plan_is_refused(self):
        resp, modify = self._switch(self.premium_monthly, current_price='price_pm')
        self.assertEqual(resp.status_code, 400)
        modify.assert_not_called()

    def test_stripe_error_changes_nothing(self):
        resp, _ = self._switch(self.court, modify_error=stripe.error.APIConnectionError('down'))
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(self.user.subscription.tier, 'premium')

    def test_member_without_a_stripe_plan_cannot_switch(self):
        self._set(stripe_subscription_id=None, tier='free')
        resp, modify = self._switch(self.court)
        self.assertEqual(resp.status_code, 400)
        modify.assert_not_called()


class PlanSyncFromStripeTest(PlanSwitchSetup):
    def test_subscription_updated_with_a_new_price_moves_the_tier(self):
        handle_subscription_updated(_stripe_sub('price_cm'))
        self.user.subscription.refresh_from_db()
        self.assertEqual(self.user.subscription.tier, 'court')
        self.assertEqual(self.user.subscription.stripe_price_id, 'price_cm')

    def test_checkout_completed_records_price_and_billing_period(self):
        self._set(stripe_subscription_id=None, tier='free', billing_period=None)
        stripe_sub = _stripe_sub('price_py')
        stripe_sub['metadata'] = {'tier': 'premium'}
        with patch.object(payment_views.stripe.Subscription, 'retrieve', return_value=stripe_sub):
            handle_checkout_session_completed(
                {'customer': 'cus_live', 'subscription': 'sub_live', 'metadata': {}})
        sub = self.user.subscription
        sub.refresh_from_db()
        self.assertEqual((sub.stripe_price_id, sub.billing_period), ('price_py', 'yearly'))


class EndedPlanEmailTest(TestCase):
    @patch('apps.accounts.payment_views.send_email')
    def test_court_member_is_told_court_ended(self, send):
        user = User.objects.create_user(username='courtie', email='c@example.com', password='pw-1234567')
        sub = user.subscription
        sub.stripe_subscription_id = 'sub_court'
        sub.tier = 'court'
        sub.save()
        handle_subscription_deleted({'id': 'sub_court'})
        kwargs = send.call_args.kwargs
        self.assertIn('Court Compliance', kwargs['subject'])
        self.assertNotIn('Premium', kwargs['plain_message'])


class PartialRefundTest(TestCase):
    def setUp(self):
        user = User.objects.create_user(username='buyer', email='b@example.com', password='pw-1234567')
        self.purchase = CourtReportPurchase.objects.create(
            user=user, period_start=date(2026, 11, 1), period_end=date(2026, 11, 30),
            amount_cents=999, status='paid', stripe_payment_intent_id='pi_report')

    def _refund(self, full):
        handle_charge_refunded({'id': 'ch_1', 'customer': None, 'payment_intent': 'pi_report',
                                'refunded': full, 'amount_refunded': 999 if full else 200})
        self.purchase.refresh_from_db()
        return self.purchase.status

    def test_partial_refund_keeps_the_purchase(self):
        self.assertEqual(self._refund(full=False), 'paid')

    def test_full_refund_revokes_it(self):
        self.assertEqual(self._refund(full=True), 'refunded')


class RevenueCatKeyTest(TestCase):
    def test_secret_key_setting_exists(self):
        self.assertTrue(hasattr(settings, 'REVENUECAT_SECRET_API_KEY'))

    @override_settings(REVENUECAT_SECRET_API_KEY='sk_secret', REVENUECAT_IOS_API_KEY='appl_public')
    def test_secret_key_is_preferred(self):
        with patch('requests.get') as get:
            get.return_value.json.return_value = {'subscriber': {}}
            payment_views._fetch_revenuecat_subscriber('$RCAnonymousID:abc')
        self.assertEqual(get.call_args.kwargs['headers']['Authorization'], 'Bearer sk_secret')
