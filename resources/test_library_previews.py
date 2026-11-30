"""The Library shows what is free and what Premium adds as previews, not as
lock icons, and the hub opens with "For you today"."""
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse

from resources.models import AudioTrack, ProgramEnrollment
from resources.reflections import REFLECTIONS, todays_reflection
from resources.test_premium_gating import make_premium

User = get_user_model()
MEDIA = tempfile.mkdtemp()


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False, MEDIA_ROOT=MEDIA)
class LibraryPreviewsTest(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        self.client.force_login(self.user)
        for slug, category, free, preview in (('urge-surfing', 'cravings', True, False),
                                              ('sleep-wind-down', 'sleep', False, True),
                                              ('body-scan', 'calm', False, False)):
            track = AudioTrack.objects.create(slug=slug, title=slug.replace('-', ' ').title(),
                                              category=category, is_free=free, is_active=True)
            track.audio.save(f'{slug}.mp3', ContentFile(b'ID3'), save=True)
            if preview:
                track.preview.save(f'{slug}-preview.mp3', ContentFile(b'ID3'), save=True)

    def page(self, name, *args):
        return self.client.get(reverse(name, args=args)).content.decode()

    def test_hub_opens_with_for_you_today(self):
        html = self.page('resources:list')
        self.assertLess(html.index('For you today'), html.index('Your recovery toolkit'))
        block = html[html.index('id="for-you"'):html.index('id="toolkit"')]
        self.assertIn(todays_reflection().title, block)
        self.assertIn(reverse('resources:program_detail', args=['first-30-days']), block)
        self.assertIn(reverse('resources:audio_detail', args=['urge-surfing']), block)
        self.assertNotIn('$', block)

    def test_hub_shows_an_enrolled_members_next_lesson(self):
        ProgramEnrollment.objects.create(user=self.user, program_slug='first-30-days')
        block = self.page('resources:list')
        block = block[block.index('id="for-you"'):block.index('id="toolkit"')]
        self.assertIn(reverse('resources:program_day', args=['first-30-days', 1]), block)

    def test_signed_out_hub_still_has_for_you_today(self):
        self.client.logout()
        html = self.page('resources:list')
        self.assertIn('For you today', html)
        self.assertIn(todays_reflection().title, html)

    def test_reflections_index_uses_chips_not_locks(self):
        html = self.page('resources:reflections')
        self.assertNotIn('🔒', html)
        self.assertNotIn('rf-lock', html)
        self.assertIn('>Free preview<', html)           # the same words as the audio list
        self.assertNotIn('>Preview<', html)
        self.assertIn('Premium adds the rest', html)

    def test_audio_index_says_free_preview_or_premium(self):
        html = self.page('resources:audio')
        self.assertNotIn('🔒', html)
        row = lambda slug: html[html.index(reverse('resources:audio_detail', args=[slug])):].split('</li>')[0]
        self.assertIn('>Free<', row('urge-surfing'))
        self.assertIn('>Free preview<', row('sleep-wind-down'))
        self.assertIn('>Premium<', row('body-scan'))

    def test_the_free_line_does_not_promise_every_calm_session(self):
        """Body scan and Self-compassion are calm sessions and are Premium."""
        for name in ('resources:audio', 'resources:reflections'):
            html = self.page(name)
            self.assertNotIn('every craving and calm session', html, name)
            self.assertIn('every craving session and several calm sessions', html, name)

    def test_premium_member_sees_no_chips_or_explainer(self):
        make_premium(self.user)
        for name in ('resources:reflections', 'resources:audio'):
            html = self.page(name)
            self.assertNotIn('rf-chip', html, name)         # not even "Free": it is all theirs
            self.assertNotIn('Premium adds the rest', html, name)

    def test_locked_pages_say_what_they_are_without_a_lock_icon(self):
        locked = next(r for r in REFLECTIONS if r != todays_reflection())
        for html in (self.page('resources:reflection_detail', locked.slug),
                     self.page('resources:audio_detail', 'sleep-wind-down')):
            self.assertIn('This one is part of Premium', html)
            self.assertNotIn('🔒', html)
