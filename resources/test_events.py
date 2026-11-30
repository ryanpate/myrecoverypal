"""Library pages record which members used them (apps.accounts.events)."""
import shutil
import tempfile
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import FeatureEvent
from resources.models import AudioTrack, ProgramDayCompletion, ProgramEnrollment
from resources.reflections import REFLECTIONS, todays_reflection
from resources.test_premium_gating import make_premium

User = get_user_model()
MEDIA = tempfile.mkdtemp()


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False, MEDIA_ROOT=MEDIA)
class LibraryEventsTest(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')
        self.client.force_login(self.user)

    def events(self, feature):
        return list(FeatureEvent.objects.filter(user=self.user, feature=feature)
                    .values_list('slug', flat=True))

    def test_library_hub(self):
        self.client.get(reverse('resources:list'))
        self.assertEqual(self.events('library_view'), [''])

    def test_reflection(self):
        slug = todays_reflection().slug
        self.client.get(reverse('resources:reflection_detail', args=[slug]))
        self.assertEqual(self.events('reflection_view'), [slug])

    def test_audio_play_only_when_allowed(self):
        free = AudioTrack.objects.create(slug='urge-surfing', title='Urge surfing',
                                         category='cravings', is_free=True, is_active=True)
        free.audio.save('urge-surfing.mp3', ContentFile(b'ID3'), save=True)
        paid = AudioTrack.objects.create(slug='sleep', title='Sleep',
                                         category='sleep', is_free=False, is_active=True)
        paid.audio.save('sleep.mp3', ContentFile(b'ID3'), save=True)
        self.client.get(reverse('resources:audio_play', args=['urge-surfing']))
        self.client.get(reverse('resources:audio_play', args=['sleep']))
        self.assertEqual(self.events('audio_play'), ['urge-surfing'])

    def test_program_lesson(self):
        ProgramEnrollment.objects.create(user=self.user, program_slug='first-30-days')
        response = self.client.get(reverse('resources:program_day', args=['first-30-days', 1]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.events('program_day_view'), ['first-30-days:1'])

    def test_workbook_download(self):
        make_premium(self.user)
        response = self.client.get(reverse('resources:workbook_pdf'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.events('workbook_download'), [''])

    def test_signed_out_library_visit_records_nothing(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('resources:list')).status_code, 200)
        self.assertEqual(FeatureEvent.objects.count(), 0)

    def test_a_locked_reading_is_not_a_view(self):
        locked = next(r for r in REFLECTIONS if r != todays_reflection())
        self.client.get(reverse('resources:reflection_detail', args=[locked.slug]))
        self.assertEqual(self.events('reflection_view'), [])

    def test_a_locked_lesson_is_not_a_view(self):
        # A free member who finished the seven free days sees a lock panel on day 8.
        enrollment = ProgramEnrollment.objects.create(user=self.user, program_slug='first-30-days')
        for day in range(1, 8):
            ProgramDayCompletion.objects.create(
                enrollment=enrollment, day=day, completed_on=date.today() - timedelta(days=9 - day))
        response = self.client.get(reverse('resources:program_day', args=['first-30-days', 8]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.events('program_day_view'), [])

    def test_opening_an_audio_page_does_not_fetch_the_file(self):
        """The file URL is what records a play, so the player must not preload it."""
        track = AudioTrack.objects.create(slug='urge-surfing', title='Urge surfing',
                                          category='cravings', is_free=True, is_active=True)
        track.audio.save('urge-surfing.mp3', ContentFile(b'ID3'), save=True)
        response = self.client.get(reverse('resources:audio_detail', args=['urge-surfing']))
        self.assertContains(response, 'preload="none"')
        self.assertEqual(self.events('audio_play'), [])
