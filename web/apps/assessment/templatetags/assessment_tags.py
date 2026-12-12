"""Boshqa ilovalar shablonlariga ulanadigan assessment bloklari.

``quizzes`` ilovasi assessment'ni import qilmaydi — test sahifasi shunchaki
``{% quiz_attempt_panel quiz %}`` tegini chaqiradi.
"""

from django import template

from apps.assessment import services
from quizkit.models import Attempt

register = template.Library()


def _minutes(seconds: int | None) -> int | None:
    return None if seconds is None else -(-seconds // 60)


@register.inclusion_tag("assessment/_quiz_panel.html", takes_context=True)
def quiz_attempt_panel(context, quiz):
    """Talaba uchun: testni boshlash/davom ettirish tugmasi va oldingi urinishlar."""
    user = context["request"].user
    active = services.active_attempt(quiz, user)
    can_start = user.has_perm("quizkit.add_attempt")
    blocked = None if active or not can_start else services.start_block_reason(quiz, user)
    return {
        "quiz": quiz,
        "course": context.get("course"),
        "active": active,
        "remaining_min": _minutes(services.remaining_seconds(active)) if active else None,
        "can_start": can_start,
        "block_reason": blocked,
        "attempts_left": services.attempts_left(quiz, user),
        "finished": services.user_attempts(quiz, user)
        .exclude(status=Attempt.Status.IN_PROGRESS)
        .order_by("-started_at"),
        "csrf_token": context.get("csrf_token"),
    }
