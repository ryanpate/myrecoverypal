"""No Branding: medallion artwork without "MY RECOVERY PAL" on the rim (Premium + paid buys)."""
import os
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image, ImageChops

from apps.accounts import milestone_image
from apps.accounts.medallion_models import KeepsakeOrder, MedallionPackPurchase
from apps.accounts.milestone_image import BADGE_STYLES, generate_milestone_image, plain_template_path
from apps.accounts.models import SavedBadge

User = get_user_model()


def _img(data):
    return Image.open(BytesIO(data)).convert('RGB')


class PlainArtworkTest(TestCase):

    def test_every_style_has_plain_artwork_matching_the_original_size(self):
        for style in BADGE_STYLES:
            path = plain_template_path(style)
            self.assertTrue(os.path.exists(path), f'missing {path}')
            original = os.path.join(milestone_image.BADGE_DIR, BADGE_STYLES[style]['file'])
            self.assertEqual(Image.open(path).size, Image.open(original).size, style)

    def test_plain_uses_different_artwork_and_cache_entry(self):
        cache.clear()
        branded = _img(generate_milestone_image(90, style='classic'))
        plain = _img(generate_milestone_image(90, style='classic', plain=True))
        self.assertIsNotNone(ImageChops.difference(branded, plain).getbbox())


def _member(username, premium=False):
    user = User.objects.create_user(username=username, email=f'{username}@example.com',
                                    password='pw')
    if premium:
        sub = user.subscription
        sub.tier, sub.status = 'premium', 'active'
        sub.save()
    return user


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class PlainImageViewTest(TestCase):

    def setUp(self):
        cache.clear()
        self.url = reverse('accounts:milestone_image', args=[90])

    def test_anyone_can_preview_plain_but_free_files_keep_the_site_stamp(self):
        branded = self.client.get(self.url, {'style': 'classic'})
        plain = self.client.get(self.url, {'style': 'classic', 'plain': '1'})
        self.assertNotEqual(branded.content, plain.content)
        stamped = generate_milestone_image(90, style='classic', plain=True, watermark=True)
        self.assertEqual(plain.content, stamped)
        self.assertEqual(plain['Cache-Control'], 'public, max-age=86400')

    def test_premium_member_gets_no_stamp_and_a_private_cache_header(self):
        self.client.force_login(_member('prem', premium=True))
        resp = self.client.get(self.url, {'style': 'classic', 'plain': '1'})
        unstamped = generate_milestone_image(90, style='classic', plain=True, watermark=False)
        self.assertEqual(resp.content, unstamped)
        self.assertEqual(resp['Cache-Control'], 'private, max-age=86400')

    def test_premium_member_without_plain_still_gets_the_normal_badge(self):
        self.client.force_login(_member('prem2', premium=True))
        resp = self.client.get(self.url, {'style': 'classic'})
        self.assertEqual(resp.content, generate_milestone_image(90, style='classic'))

    def test_share_page_passes_plain_to_the_og_image(self):
        resp = self.client.get(reverse('accounts:milestone_share', args=[90]),
                               {'style': 'classic', 'plain': '1'})
        self.assertContains(resp, 'plain=1')


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class PlainCreatorPageTest(TestCase):

    def test_toggle_and_hidden_fields(self):
        resp = self.client.get(reverse('accounts:milestone_badge_creator'))
        self.assertContains(resp, 'id="badge-plain"')
        self.assertContains(resp, '<input type="hidden" name="plain">', count=2)
        self.assertContains(resp, 'free downloads keep the site stamp')

    def test_premium_copy(self):
        self.client.force_login(_member('prem3', premium=True))
        resp = self.client.get(reverse('accounts:milestone_badge_creator'))
        self.assertContains(resp, 'the site stamp off your download')
        self.assertNotContains(resp, 'free downloads keep the site stamp')


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class PlainSavedTest(TestCase):

    def setUp(self):
        cache.clear()

    def test_save_badge_keeps_plain_and_gallery_link_includes_it(self):
        user = _member('saver')
        self.client.force_login(user)
        self.client.post(reverse('accounts:save_badge'),
                         {'days': '90', 'style': 'classic', 'plain': '1'})
        badge = SavedBadge.objects.get(user=user)
        self.assertTrue(badge.plain)
        self.assertIn('plain=1', badge.query_string())

    def test_feed_post_is_unstamped_only_for_premium(self):
        captured = {}

        def fake_generate(*args, **kwargs):
            captured.update(kwargs)
            return b'png'

        for premium, expected_watermark in ((False, True), (True, False)):
            self.client.force_login(_member(f'feed{premium}', premium=premium))
            with patch('apps.accounts.milestone_image.generate_milestone_image',
                       side_effect=fake_generate), \
                 patch('apps.accounts.models.SocialPost.objects.create',
                       return_value=SimpleNamespace(id=1)):
                self.client.post(reverse('accounts:share_milestone_to_feed'),
                                 {'days': '90', 'style': 'classic', 'plain': '1'})
            self.assertTrue(captured['plain'])
            self.assertEqual(captured['watermark'], expected_watermark)


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class PlainPurchaseTest(TestCase):

    @patch('apps.accounts.medallion_pack_views.stripe.checkout.Session.create')
    def test_any_pack_buyer_can_choose_plain(self, create):
        create.return_value = SimpleNamespace(id='cs_plain', url='https://checkout.stripe.test/p')
        self.client.post(reverse('accounts:medallion_pack_checkout'),
                         {'days': '90', 'style': 'classic', 'plain': '1'})
        purchase = MedallionPackPurchase.objects.get()
        self.assertTrue(purchase.plain)
        self.assertTrue(purchase.badge_kwargs()['plain'])

    def test_keepsake_renders_with_plain(self):
        order = KeepsakeOrder(days=90, style='classic', product='mug', plain=True)
        self.assertTrue(order.badge_kwargs()['plain'])
