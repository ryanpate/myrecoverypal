"""Which features a member used, and on which days.

One row per member, feature, slug and local day: enough to count the
people who used something, with no content and no per-click history.
"""
from django.conf import settings
from django.db import models


class FeatureEvent(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='feature_events')
    feature = models.CharField(max_length=40)
    slug = models.CharField(max_length=120, blank=True)
    day = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'feature', 'slug', 'day')
        indexes = [models.Index(fields=['feature', 'day'])]

    def __str__(self):
        return f'{self.feature} {self.slug} {self.day}'
