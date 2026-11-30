"""Start (or stop) the welcome_flow A/B test.

    python manage.py init_welcome_test          # create + start: new signups split 50/50
    python manage.py init_welcome_test --stop   # stop assigning; signups land on Today again

Stopping never changes anyone already assigned. See apps/accounts/welcome.py.
"""
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.welcome import TEST_NAME, setup_test


class Command(BaseCommand):
    help = 'Start or stop the welcome_flow A/B test.'

    def add_arguments(self, parser):
        parser.add_argument('--stop', action='store_true')

    def handle(self, *args, **opts):
        test = setup_test()
        if opts['stop']:
            test.is_active = False
            test.end_date = timezone.now()
            test.save(update_fields=['is_active', 'end_date'])
            self.stdout.write(self.style.SUCCESS(
                f'Stopped {TEST_NAME}. New signups land on Today; members already in the '
                'welcome arm keep their setup list.'))
            return
        if not test.is_active or test.end_date:
            test.is_active, test.end_date = True, None
            test.save(update_fields=['is_active', 'end_date'])
        self.stdout.write(self.style.SUCCESS(
            f'{TEST_NAME} is running: new signups split 50/50 between landing on Today (control) '
            'and the welcome screen. Results: python manage.py engagement_report'))
