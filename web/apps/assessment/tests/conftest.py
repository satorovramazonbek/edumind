from datetime import timedelta
from decimal import Decimal

import pytest
from django.http import QueryDict
from django.utils import timezone

from quizkit.models import Choice, Question, QuestionType, Quiz
from quizkit.services import set_manual_questions


@pytest.fixture
def enrolled(course, student):
    course.students.add(student)
    return student


def _question(teacher, course, qtype, text, choices, points="1", explanation=""):
    q = Question(
        owner=teacher, type=qtype, text=text, points=Decimal(points), explanation=explanation
    )
    q.context = course
    q.save()
    for i, (choice_text, correct) in enumerate(choices):
        Choice.objects.create(question=q, text=choice_text, is_correct=correct, order=i)
    return q


@pytest.fixture
def questions(teacher, course):
    single = _question(
        teacher,
        course,
        QuestionType.SINGLE,
        "2 + 2 = ?",
        [("4", True), ("5", False), ("22", False)],
        explanation="Oddiy qo'shish.",
    )
    multiple = _question(
        teacher,
        course,
        QuestionType.MULTIPLE,
        "Juft sonlar?",
        [("2", True), ("3", False), ("4", True), ("5", False)],
        points="2",
    )
    short = _question(
        teacher, course, QuestionType.SHORT, "O'zbekiston poytaxti?", [("Toshkent", True)]
    )
    return {"single": single, "multiple": multiple, "short": short}


@pytest.fixture
def quiz(teacher, course, questions):
    q = Quiz(
        owner=teacher,
        title="Oraliq nazorat",
        time_limit_min=10,
        max_attempts=2,
        scoring="all_or_nothing",
        shuffle=False,
        shuffle_choices=False,
        is_published=True,
    )
    q.context = course
    q.save()
    set_manual_questions(q, [questions[k].pk for k in ("single", "multiple", "short")])
    return q


def choice(question, text):
    return question.choices.get(text=text)


@pytest.fixture
def correct_data(questions):
    """Hamma savolga to'g'ri javob (forma ko'rinishida)."""
    data = QueryDict(mutable=True)
    data.setlist(f"q-{questions['single'].pk}", [str(choice(questions["single"], "4").pk)])
    data.setlist(
        f"q-{questions['multiple'].pk}",
        [str(choice(questions["multiple"], t).pk) for t in ("2", "4")],
    )
    data[f"q-{questions['short'].pk}"] = "  toshkent "
    return data


@pytest.fixture
def past():
    """``now`` dan ``minutes`` daqiqa oldingi vaqt."""

    def _past(minutes):
        return timezone.now() - timedelta(minutes=minutes)

    return _past
