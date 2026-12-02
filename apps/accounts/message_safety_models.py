"""Records behind direct-message scam protection.

Nothing here is deleted by the app. Reports keep a copy of the message so they
stay reviewable after the recipient deletes it, and every automatic or staff
action is written to MessageModerationLog.
"""
from django.conf import settings
from django.db import models
from django.utils import timezone


class MessageReport(models.Model):
    STATUS_OPEN = 'open'
    STATUS_DISMISSED = 'dismissed'
    STATUS_ACTIONED = 'actioned'
    STATUS_CHOICES = [
        (STATUS_OPEN, 'Open'),
        (STATUS_DISMISSED, 'Dismissed'),
        (STATUS_ACTIONED, 'Actioned'),
    ]

    message = models.ForeignKey(
        'accounts.SupportMessage', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='reports')
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name='message_reports_made')
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name='message_reports_received')
    # Copy of the message at the time of the report
    subject = models.CharField(max_length=200, blank=True)
    body = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_OPEN,
                              db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if self.message_id and not self.pk:
            self.sender_id = self.sender_id or self.message.sender_id
            self.subject = self.subject or self.message.subject
            self.body = self.body or self.message.message
        super().save(*args, **kwargs)

    def __str__(self):
        return f'Report {self.pk} on message {self.message_id}'


class MessagingSuspensionQuerySet(models.QuerySet):
    def active(self):
        return self.filter(lifted_at__isnull=True)


class MessagingSuspension(models.Model):
    """While active, everything the member sends is held for review."""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='messaging_suspensions')
    reason = models.CharField(max_length=200, blank=True)
    message = models.ForeignKey(
        'accounts.SupportMessage', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    lifted_at = models.DateTimeField(null=True, blank=True)
    lifted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='+')

    objects = MessagingSuspensionQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at']

    def lift(self, by=None):
        self.lifted_at = timezone.now()
        self.lifted_by = by
        self.save(update_fields=['lifted_at', 'lifted_by'])

    def __str__(self):
        return f'{self.user} suspended {self.created_at:%Y-%m-%d}'


class MessageModerationLog(models.Model):
    ACTION_CHOICES = [
        ('auto_hold', 'Held automatically'),
        ('auto_suspend', 'Sending suspended automatically'),
        ('report', 'Reported by a member'),
        ('approve', 'Approved and delivered'),
        ('reject', 'Rejected'),
        ('reject_ban', 'Rejected and sender deactivated'),
        ('dismiss_report', 'Report dismissed'),
        ('lift_suspension', 'Suspension lifted'),
    ]

    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    # Null for automatic actions
    moderator = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='+')
    message = models.ForeignKey(
        'accounts.SupportMessage', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='+')
    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='+')
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.get_action_display()} ({self.created_at:%Y-%m-%d %H:%M})'
