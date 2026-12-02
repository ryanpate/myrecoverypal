from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import SupportMessage

User = get_user_model()


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class MessageOpensTest(TestCase):
    """A message in the inbox can be opened to read all of it."""

    def setUp(self):
        self.me = User.objects.create_user('reader', 'reader@example.com', 'pw-12345!')
        sender = User.objects.create_user('writer', 'writer@example.com', 'pw-12345!')
        self.body = ' '.join(f'word{i}' for i in range(60)) + '\n\nLast line.'
        self.msg = SupportMessage.objects.create(
            sender=sender, recipient=self.me, subject='Hello', message=self.body)
        self.client.force_login(self.me)

    def test_full_message_is_on_the_page(self):
        html = self.client.get(reverse('accounts:messages')).content.decode()
        # The preview stops at 20 words; the full body must be there too.
        self.assertIn('word59', html)
        self.assertIn('Last line.', html)
        self.assertIn(f'id="message-full-{self.msg.id}"', html)

    def test_row_is_an_expandable_control(self):
        html = self.client.get(reverse('accounts:messages')).content.decode()
        self.assertIn(f'aria-controls="message-full-{self.msg.id}"', html)
        self.assertIn('aria-expanded="false"', html)
        # The old dead link to a non-existent anchor is gone.
        self.assertNotIn("window.location.href='#message-", html)
