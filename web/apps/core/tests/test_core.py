from decimal import Decimal

import pytest
from django.core.management import call_command

from apps.accounts.models import User
from apps.core.utils import INVITE_ALPHABET, generate_code, percent
from apps.courses.models import Course


def test_generate_code_length_and_alphabet():
    code = generate_code(10)
    assert len(code) == 10
    assert set(code) <= set(INVITE_ALPHABET)
    assert not set("O0I1") & set(code)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("part", "whole", "expected"),
    [
        (Decimal("2.5"), Decimal("4"), 63),  # round() bu yerda 62 beradi
        (1, 8, 13),  # 12,5
        (1, 3, 33),
        (0, 5, 0),
        (5, 5, 100),
        (None, 5, None),
        (0, 0, None),
    ],
)
def test_percent_rounds_half_up(part, whole, expected):
    assert percent(part, whole) == expected


def test_owned_model_is_owned_by(course, teacher, student):
    assert course.is_owned_by(teacher)
    assert not course.is_owned_by(student)


@pytest.mark.django_db
def test_timestamps_set(course):
    assert course.created_at and course.updated_at


@pytest.mark.django_db
def test_seed_demo_is_idempotent():
    call_command("seed_demo")
    call_command("seed_demo")
    assert User.objects.count() == 4
    course = Course.objects.get()
    assert course.topics.count() == 4
    assert course.students.count() == 2
    from quizkit.models import Question, Quiz

    assert Question.objects.for_context(course).count() == 8
    assert Quiz.objects.for_context(course).count() == 2
