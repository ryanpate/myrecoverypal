from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, SuspiciousOperation
from django.test import RequestFactory, TestCase

from apps.core.views import custom_400, custom_403


class ErrorTemplateTests(TestCase):
    """The 403 and 400 handlers render templates that must exist (Sentry: TemplateDoesNotExist 403.html)."""

    def setUp(self):
        self.factory = RequestFactory()

    def _request(self):
        from django.contrib.auth.models import AnonymousUser
        request = self.factory.get('/somewhere/')
        request.user = AnonymousUser()
        return request

    def test_403_handler_renders(self):
        response = custom_403(self._request(), PermissionDenied())
        self.assertEqual(response.status_code, 403)
        self.assertIn(b'Access Denied', response.content)
        self.assertIn(b'noindex', response.content)

    def test_400_handler_renders(self):
        response = custom_400(self._request(), SuspiciousOperation())
        self.assertEqual(response.status_code, 400)
        self.assertIn(b'Bad Request', response.content)

    def test_staff_without_permission_gets_403_page_in_admin(self):
        User = get_user_model()
        staff = User.objects.create_user(
            username='staffer', email='staffer@example.com', password='pw-12345!', is_staff=True,
        )
        target = User.objects.create_user(
            username='member', email='member@example.com', password='pw-12345!',
        )
        self.client.force_login(staff)
        self.client.raise_request_exception = False
        response = self.client.get(
            f'/admin/accounts/user/{target.pk}/change/', HTTP_HOST='www.myrecoverypal.com', secure=True,
        )
        self.assertEqual(response.status_code, 403)
