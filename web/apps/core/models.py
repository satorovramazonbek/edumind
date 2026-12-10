"""Boshqa ilovalarda qayta ishlatiladigan abstract modellar."""

from django.conf import settings
from django.db import models


class TimeStampedModel(models.Model):
    """Yaratilgan va o'zgartirilgan vaqtni avtomatik saqlaydi."""

    created_at = models.DateTimeField("yaratilgan", auto_now_add=True)
    updated_at = models.DateTimeField("o'zgartirilgan", auto_now=True)

    class Meta:
        abstract = True


class OwnedModel(TimeStampedModel):
    """Egasi (yaratgan foydalanuvchi) bo'lgan obyekt."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="%(app_label)s_%(class)s_set",
        verbose_name="egasi",
    )

    class Meta:
        abstract = True

    def is_owned_by(self, user) -> bool:
        return user.is_authenticated and self.owner_id == user.pk
