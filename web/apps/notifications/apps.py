from django.apps import AppConfig
from django.conf import settings


class NotificationsConfig(AppConfig):
    name = "apps.notifications"
    label = "notifications"
    verbose_name = "Bildirishnomalar"

    def ready(self):
        from . import receivers  # noqa: F401
        from .channels import get_channel

        # Sozlamadagi xato nom birinchi xabarda emas, ishga tushishda bilinsin
        for name in settings.NOTIFICATION_CHANNELS:
            get_channel(name)
