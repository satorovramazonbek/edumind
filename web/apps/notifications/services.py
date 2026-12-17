"""Bildirishnoma servislari (Facade): matnni tuzish va barcha kanallarga yuborish."""

from __future__ import annotations

from collections.abc import Iterable

from django.conf import settings
from django.template.defaultfilters import floatformat
from django.urls import reverse
from django.utils import timezone

from apps.core.utils import percent
from apps.courses.models import Course
from quizkit.models import Attempt, Quiz

from .channels import get_channel
from .models import Notification

TITLE_MAX = Notification._meta.get_field("title").max_length


def notify(users: Iterable, *, event: str, title: str, body: str = "", url: str = "") -> None:
    """Har bir foydalanuvchiga ``NOTIFICATION_CHANNELS`` dagi har bir kanal orqali xabar beradi.

    Yuborib bo'lmagan xabar ham saqlanadi, faqat ``sent_at`` bo'sh qoladi.
    """
    users = list(users)
    for name in settings.NOTIFICATION_CHANNELS:
        notifications = Notification.objects.bulk_create(
            Notification(
                user=user, channel=name, event=event, title=title[:TITLE_MAX], body=body, url=url
            )
            for user in users
        )
        sent = get_channel(name).send(notifications)
        Notification.objects.filter(pk__in=[n.pk for n in sent]).update(sent_at=timezone.now())


def _quiz_details(quiz: Quiz) -> str:
    parts = []
    if quiz.opens_at:
        parts.append(f"Ochiladi: {timezone.localtime(quiz.opens_at):%d.%m.%Y %H:%M}.")
    if quiz.closes_at:
        parts.append(f"Yopiladi: {timezone.localtime(quiz.closes_at):%d.%m.%Y %H:%M}.")
    if quiz.time_limit_min:
        parts.append(f"Vaqt: {quiz.time_limit_min} daqiqa.")
    return " ".join(parts)


def notify_quiz_published(quiz: Quiz) -> None:
    """Kurs talabalariga yangi test haqida xabar.

    Test e'londan olinib, qayta e'lon qilinsa, avval xabar olganlarga takror yuborilmaydi.
    """
    course = quiz.context
    if not isinstance(course, Course):
        return
    url = reverse("quizzes:detail", args=[course.pk, quiz.pk])
    event = Notification.Event.QUIZ_PUBLISHED
    already = Notification.objects.filter(event=event, url=url).values("user_id")
    notify(
        course.students.filter(is_active=True).exclude(pk__in=already),
        event=event,
        title=f"Yangi test: {quiz.title}",
        body=f"“{course.title}” kursida yangi test e'lon qilindi. {_quiz_details(quiz)}".strip(),
        url=url,
    )


def notify_attempt_graded(attempt: Attempt) -> None:
    """Talabaga natijasi haqida xabar."""
    quiz = attempt.quiz
    if not isinstance(quiz.context, Course):
        return
    score, max_score = floatformat(attempt.score, -2), floatformat(attempt.max_score, -2)
    body = f"Ball: {score} / {max_score}"
    value = percent(attempt.score, attempt.max_score)
    body += f" ({value}%)." if value is not None else "."
    if attempt.status == Attempt.Status.EXPIRED:
        body = f"Vaqt tugagani uchun test avtomatik topshirildi. {body}"
    notify(
        [attempt.user],
        event=Notification.Event.ATTEMPT_GRADED,
        title=f"Natija chiqdi: {quiz.title}",
        body=body,
        url=reverse("assessment:result", args=[attempt.pk]),
    )


def unread_count(user) -> int:
    return Notification.objects.inbox(user).unread().count()


def mark_all_read(user) -> int:
    return Notification.objects.inbox(user).unread().update(is_read=True)
