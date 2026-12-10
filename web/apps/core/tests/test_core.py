import pytest
from django.core.management import call_command

from apps.accounts.models import User
from apps.core.utils import INVITE_ALPHABET, generate_code
from apps.courses.models import Course


def test_generate_code_length_and_alphabet():
    code = generate_code(10)
    assert len(code) == 10
    assert set(code) <= set(INVITE_ALPHABET)
    assert not set("O0I1") & set(code)


@pytest.mark.django_db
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
