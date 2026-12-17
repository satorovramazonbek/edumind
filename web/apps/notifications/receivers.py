"""quizkit signallarini tinglash (Observer).

Test va baholash kodi bildirishnomalar borligini bilmaydi. Xabar yuborishdagi xato
testni e'lon qilish yoki topshirishni to'xtatmaydi: u faqat logga yoziladi.
"""

import logging

from django.dispatch import receiver

from quizkit.signals import attempt_graded, quiz_published

from . import services

logger = logging.getLogger(__name__)


@receiver(quiz_published, dispatch_uid="notifications_quiz_published")
def on_quiz_published(sender, quiz, **kwargs):
    try:
        services.notify_quiz_published(quiz)
    except Exception:
        logger.exception("Yangi test haqida xabar yuborilmadi: quiz=%s", quiz.pk)


@receiver(attempt_graded, dispatch_uid="notifications_attempt_graded")
def on_attempt_graded(sender, attempt, **kwargs):
    try:
        services.notify_attempt_graded(attempt)
    except Exception:
        logger.exception("Natija haqida xabar yuborilmadi: attempt=%s", attempt.pk)
