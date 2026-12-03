"""The optional short message printed on a medallion (e.g. "One day at a time")."""
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image, ImageChops

from apps.accounts.medallion_models import KeepsakeOrder, MedallionPackPurchase
from apps.accounts.milestone_image import clean_message, generate_milestone_image
from apps.accounts.models import SavedBadge

User = get_user_model()

MESSAGE = 'One day at a time'


def _img(data):
    return Image.open(BytesIO(data)).convert('RGB')


class CleanMessageTest(TestCase):

    def test_keeps_everyday_punctuation(self):
        self.assertEqual(clean_message("Happy 1 year, Dad! Love you."), "Happy 1 year, Dad! Love you.")

    def test_strips_markup_and_collapses_whitespace(self):
        self.assertEqual(clean_message('<b>One</b>\n\n day  '), 'bOneb day')

    def test_caps_at_forty_characters(self):
        self.assertEqual(len(clean_message('x' * 100)), 40)


class MessageRenderTest(TestCase):

    def setUp(self):
        cache.clear()

    def test_message_changes_the_image(self):
        plain = _img(generate_milestone_image(90, name='Sam'))
        with_msg = _img(generate_milestone_image(90, name='Sam', message=MESSAGE))
        self.assertIsNotNone(ImageChops.difference(plain, with_msg).getbbox())

    def test_message_is_part_of_the_cache_key(self):
        a = generate_milestone_image(90, message='First message')
        b = generate_milestone_image(90, message='Second message')
        self.assertNotEqual(a, b)

    def test_text_stays_inside_the_center_circle(self):
        """A long wrapped message must not spill onto the medallion's artwork."""
        plain = _img(generate_milestone_image(1095, style='classic', time_format='years'))
        with_msg = _img(generate_milestone_image(
            1095, style='classic', time_format='years', name='Philip',
            message='Happy 3 years Dad, we love you so much!'))
        left, top, right, bottom = ImageChops.difference(plain, with_msg).getbbox()
        # Center circle: 34% of the 1080px badge, centered on 540.
        radius = 1080 * 0.34 / 2
        self.assertGreater(left, 540 - radius)
        self.assertLess(right, 540 + radius)
        self.assertGreater(top, 540 - radius)
        self.assertLess(bottom, 540 + radius)

    def test_hd_render_with_message(self):
        hd = _img(generate_milestone_image(90, message=MESSAGE, size=2048, watermark=False))
        self.assertEqual(hd.size, (2048, 2048))


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class MessageImageViewTest(TestCase):

    def test_image_view_draws_the_message(self):
        url = reverse('accounts:milestone_image', args=[90])
        plain = self.client.get(url, {'style': 'classic'})
        with_msg = self.client.get(url, {'style': 'classic', 'message': MESSAGE})
        self.assertEqual(with_msg.status_code, 200)
        self.assertNotEqual(plain.content, with_msg.content)

    def test_share_page_carries_the_message_into_the_og_image(self):
        resp = self.client.get(reverse('accounts:milestone_share', args=[90]),
                               {'style': 'classic', 'message': MESSAGE})
        self.assertContains(resp, 'message=One+day+at+a+time')


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class MessageCreatorPageTest(TestCase):

    def test_creator_has_message_field_wired_into_every_form(self):
        resp = self.client.get(reverse('accounts:milestone_badge_creator'))
        self.assertContains(resp, 'id="badge-message"')
        self.assertContains(resp, 'maxlength="40"')
        # HD pack form and keepsake form both freeze the message.
        self.assertContains(resp, '<input type="hidden" name="message">', count=2)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class MessageSavedTest(TestCase):

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='phil', email='phil@example.com',
                                             password='pw')
        self.client.login(username='phil', password='pw')

    def test_save_badge_stores_message_and_gallery_link_includes_it(self):
        resp = self.client.post(reverse('accounts:save_badge'), {
            'days': '90', 'style': 'classic', 'name': 'Phil', 'message': MESSAGE,
        })
        self.assertEqual(resp.status_code, 200)
        badge = SavedBadge.objects.get(user=self.user)
        self.assertEqual(badge.message, MESSAGE)
        self.assertIn('message=One+day+at+a+time', badge.query_string())

    def test_same_design_with_different_message_is_a_separate_badge(self):
        url = reverse('accounts:save_badge')
        self.client.post(url, {'days': '90', 'style': 'classic', 'message': 'A'})
        self.client.post(url, {'days': '90', 'style': 'classic', 'message': 'B'})
        self.assertEqual(SavedBadge.objects.filter(user=self.user).count(), 2)

    def test_share_to_feed_saves_message(self):
        with patch('apps.accounts.models.SocialPost.objects.create',
                   return_value=SimpleNamespace(id=1)):
            resp = self.client.post(reverse('accounts:share_milestone_to_feed'), {
                'days': '90', 'style': 'classic', 'message': MESSAGE,
            })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(SavedBadge.objects.get(user=self.user).message, MESSAGE)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class MessagePurchaseTest(TestCase):

    def setUp(self):
        cache.clear()

    @patch('apps.accounts.medallion_pack_views.stripe.checkout.Session.create')
    def test_pack_purchase_freezes_the_message(self, create):
        create.return_value = SimpleNamespace(id='cs_msg', url='https://checkout.stripe.test/m')
        self.client.post(reverse('accounts:medallion_pack_checkout'), {
            'days': '90', 'style': 'classic', 'message': MESSAGE + ' <script>',
        })
        purchase = MedallionPackPurchase.objects.get()
        self.assertEqual(purchase.message, MESSAGE + ' script')
        self.assertEqual(purchase.badge_kwargs()['message'], MESSAGE + ' script')

    def test_keepsake_order_renders_with_its_message(self):
        order = KeepsakeOrder(days=90, style='classic', product='mug', message=MESSAGE)
        self.assertEqual(order.badge_kwargs()['message'], MESSAGE)
