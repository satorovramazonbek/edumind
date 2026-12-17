from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class NotificationQuerySet(models.QuerySet):
    def inbox(self, user):
        """Foydalanuvchining saytdagi bildirishnomalari (email nusxalari kirmaydi)."""
        return self.filter(user=user, channel=Notification.Channel.IN_APP)

    def unread(self):
        return self.filter(is_read=False)


class Notification(TimeStampedModel):
    """Bitta foydalanuvchiga bitta kanal orqali yuborilgan xabar."""

    class Channel(models.TextChoices):
        IN_APP = "in_app", "Sayt ichida"
        EMAIL = "email", "Email"

    class Event(models.TextChoices):
        QUIZ_PUBLISHED = "quiz_published", "Yangi test"
        ATTEMPT_GRADED = "attempt_graded", "Natija chiqdi"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
        verbose_name="foydalanuvchi",
    )
    channel = models.CharField("kanal", max_length=16, choices=Channel.choices)
    event = models.CharField("hodisa", max_length=32, choices=Event.choices)
    title = models.CharField("sarlavha", max_length=255)
    body = models.TextField("matn", blank=True)
    url = models.CharField("havola", max_length=255, blank=True, help_text="Sayt ichidagi yo'l.")
    is_read = models.BooleanField("o'qilgan", default=False)
    sent_at = models.DateTimeField(
        "yuborilgan", null=True, blank=True, help_text="Bo'sh — yuborib bo'lmagan."
    )

    objects = NotificationQuerySet.as_manager()

    class Meta:
        verbose_name = "bildirishnoma"
        verbose_name_plural = "bildirishnomalar"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["user", "channel", "is_read"], name="notif_user_channel_read_idx")
        ]

    def __str__(self):
        return f"{self.user}: {self.title}"
