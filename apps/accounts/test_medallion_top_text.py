"""Top text: the member's own words curved along the top rim, and setting the time when signed in."""
from datetime import timedelta
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image, ImageChops

from apps.accounts.medallion_models import KeepsakeOrder, MedallionPackPurchase
from apps.accounts.milestone_image import clean_top_text, generate_milestone_image
from apps.accounts.models import SavedBadge

User = get_user_model()
TOP = 'Happy 3 years Dad'


def _img(data):
    return Image.open(BytesIO(data)).convert('RGB')


class TopTextRenderTest(TestCase):

    def setUp(self):
        cache.clear()

    def test_clean_top_text_caps_at_thirty(self):
        self.assertEqual(len(clean_top_text('x' * 50)), 30)
        self.assertEqual(clean_top_text('<b>Dad</b>  '), 'bDadb')

    def test_top_text_is_drawn_in_the_top_rim_band_only(self):
        plain = _img(generate_milestone_image(1095, style='classic', plain=True, watermark=False))
        topped = _img(generate_milestone_image(1095, style='classic', top_text=TOP, watermark=False))
        left, top, right, bottom = ImageChops.difference(plain, topped).getbbox()
        # Upper part of the coin, outside the center circle (34% wide, centered on 540).
        self.assertLess(bottom, 540 - 1080 * 0.34 / 2)
        self.assertGreater(top, 540 - 540 * 0.85)

    def test_top_text_implies_the_plain_artwork(self):
        topped = _img(generate_milestone_image(90, style='classic', top_text=TOP, watermark=False))
        branded = _img(generate_milestone_image(90, style='classic', watermark=False))
        # The branded rim lettering is gone, so the images differ even where top text isn't drawn.
        lower = (0, 600, 1080, 1080)
        self.assertIsNotNone(ImageChops.difference(topped.crop(lower), branded.crop(lower)).getbbox())

    def test_long_text_still_fits_and_hd_works(self):
        hd = _img(generate_milestone_image(90, top_text='W' * 30, size=2048, watermark=False))
        self.assertEqual(hd.size, (2048, 2048))

    def test_top_text_is_part_of_the_cache_key(self):
        self.assertNotEqual(generate_milestone_image(90, top_text='One'),
                            generate_milestone_image(90, top_text='Two'))


def _member(username, **extra):
    return User.objects.create_user(username=username, email=f'{username}@example.com',
                                    password='pw', **extra)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class TopTextViewTest(TestCase):

    def setUp(self):
        cache.clear()

    def test_image_view_draws_top_text_with_the_stamp_for_free(self):
        url = reverse('accounts:milestone_image', args=[90])
        resp = self.client.get(url, {'style': 'classic', 'top_text': TOP})
        self.assertEqual(resp.content, generate_milestone_image(
            90, style='classic', plain=True, top_text=TOP, watermark=True))

    def test_share_page_passes_top_text_to_the_og_image(self):
        resp = self.client.get(reverse('accounts:milestone_share', args=[90]),
                               {'style': 'classic', 'top_text': TOP})
        self.assertContains(resp, 'top_text=Happy+3+years+Dad')

    def test_save_badge_keeps_top_text(self):
        user = _member('topsaver')
        self.client.force_login(user)
        self.client.post(reverse('accounts:save_badge'),
                         {'days': '1095', 'style': 'classic', 'top_text': TOP})
        badge = SavedBadge.objects.get(user=user)
        self.assertEqual(badge.top_text, TOP)
        self.assertTrue(badge.plain)
        self.assertIn('top_text=Happy+3+years+Dad', badge.query_string())

    @patch('apps.accounts.medallion_pack_views.stripe.checkout.Session.create')
    def test_pack_purchase_freezes_top_text(self, create):
        create.return_value = SimpleNamespace(id='cs_top', url='https://checkout.stripe.test/t')
        self.client.post(reverse('accounts:medallion_pack_checkout'),
                         {'days': '1095', 'style': 'classic', 'top_text': TOP})
        purchase = MedallionPackPurchase.objects.get()
        self.assertEqual(purchase.badge_kwargs()['top_text'], TOP)
        self.assertTrue(purchase.plain)

    def test_keepsake_renders_with_top_text(self):
        order = KeepsakeOrder(days=90, style='classic', product='mug', top_text=TOP)
        self.assertEqual(order.badge_kwargs()['top_text'], TOP)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class CreatorTimeAndTopTextTest(TestCase):

    def test_page_has_top_text_box_and_hidden_fields(self):
        resp = self.client.get(reverse('accounts:milestone_badge_creator'))
        self.assertContains(resp, 'id="badge-top-text"')
        self.assertContains(resp, '<input type="hidden" name="top_text">', count=2)

    def test_signed_in_member_can_set_the_time(self):
        """Members used to get no time box at all, so a coin for someone else's years was impossible."""
        user = _member('timer')
        user.sobriety_date = timezone.localdate() - timedelta(days=200)
        user.save()
        self.client.force_login(user)
        resp = self.client.get(reverse('accounts:milestone_badge_creator'))
        self.assertContains(resp, 'id="anon-days-value"')
        self.assertContains(resp, 'Filled in from your sobriety date')

    def test_member_without_sobriety_date_can_set_the_time(self):
        self.client.force_login(_member('nodate'))
        resp = self.client.get(reverse('accounts:milestone_badge_creator'))
        self.assertContains(resp, 'id="anon-days-value"')
        self.assertNotContains(resp, 'Filled in from your sobriety date')
