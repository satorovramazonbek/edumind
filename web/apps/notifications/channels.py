"""Xabar yuborish kanallari (Strategy) va ularning reyestri (Factory).

Yangi kanal (masalan, Telegram) — ``Channel`` dan meros olgan bitta klass,
``Notification.Channel`` dagi nomi va ``NOTIFICATION_CHANNELS`` sozlamasi.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from collections.abc import Iterable

from django.conf import settings
from django.core.mail import EmailMessage, get_connection
from django.template.loader import render_to_string

from .models import Notification

logger = logging.getLogger(__name__)

_REGISTRY: dict[str, type[Channel]] = {}


def register_channel(cls: type[Channel]) -> type[Channel]:
    _REGISTRY[cls.name] = cls
    return cls


def get_channel(name: str) -> Channel:
    try:
        return _REGISTRY[name]()
    except KeyError as exc:
        raise ValueError(
            f"Noma'lum xabar kanali: {name!r}. Mavjudlari: {', '.join(sorted(_REGISTRY))}"
        ) from exc


class Channel(ABC):
    name: str

    @abstractmethod
    def send(self, notifications: Iterable[Notification]) -> list[Notification]:
        """Xabarlarni yuboradi va faqat yuborilganlarini qaytaradi. Xato ko'tarmaydi."""


@register_channel
class InAppChannel(Channel):
    """Sayt ichida: bazadagi yozuvning o'zi xabar, boshqa hech narsa yuborilmaydi."""

    name = Notification.Channel.IN_APP

    def send(self, notifications):
        return list(notifications)


@register_channel
class EmailChannel(Channel):
    """Email: hamma xat bitta ulanish orqali ketadi, bitta xato qolganlarini to'xtatmaydi."""

    name = Notification.Channel.EMAIL

    def send(self, notifications):
        sent = []
        try:
            with get_connection() as connection:
                for notification in notifications:
                    try:
                        self.build_message(notification, connection).send()
                    except Exception:
                        logger.exception("Email yuborilmadi: notification=%s", notification.pk)
                    else:
                        sent.append(notification)
        except Exception:
            logger.exception("Email serveriga ulanib bo'lmadi")
        return sent

    def build_message(self, notification: Notification, connection) -> EmailMessage:
        link = settings.SITE_URL.rstrip("/") + notification.url if notification.url else ""
        body = render_to_string(
            "notifications/email.txt", {"notification": notification, "link": link}
        )
        # Mavzuda yangi qator bo'lishi mumkin emas
        subject = "EduMind: " + " ".join(notification.title.split())
        return EmailMessage(subject, body, to=[notification.user.email], connection=connection)
