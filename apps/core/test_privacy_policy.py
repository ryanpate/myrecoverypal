"""Privacy policy names every service that receives member data (2026-12-05).

Anchor's replies, check-in openers and morning-after follow-ups are written
by Anthropic's API (apps/accounts/coach_service.py), so it must be listed.
"""
from django.test import TestCase, override_settings
from django.urls import reverse


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class PrivacyPolicyTests(TestCase):
    def test_lists_anthropic_for_the_ai_coach(self):
        html = self.client.get(reverse('core:privacy')).content.decode()
        self.assertIn('<strong>Anthropic:</strong>', html)
        self.assertIn('AI Coach Conversations', html)
        self.assertIn('whether or not they have used Anchor', html)
