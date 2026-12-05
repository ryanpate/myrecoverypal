"""No Android app is published (Ryan, 2026-12-05), so app markup must not
list Android as an operating system. The site still works in Android
browsers and can be added to the home screen (/install/), which is fine."""
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase


class NoAndroidAppClaimTests(SimpleTestCase):
    def test_no_template_lists_android_as_an_operating_system(self):
        offenders = []
        for folder in ('apps', 'templates', 'resources'):
            for path in (Path(settings.BASE_DIR) / folder).rglob('*.html'):
                for line in path.read_text(encoding='utf-8', errors='ignore').splitlines():
                    if '"operatingSystem"' in line and 'Android' in line:
                        offenders.append(str(path.relative_to(settings.BASE_DIR)))
        self.assertEqual(offenders, [])
