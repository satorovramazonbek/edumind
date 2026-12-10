import pytest
from django.contrib.auth import get_user_model

from quizkit.models import Choice, Difficulty, Question, QuestionType, Quiz
from tests.testapp.models import Course, Topic


@pytest.fixture
def user(db):
    return get_user_model().objects.create_user(username="ustoz", password="x")


@pytest.fixture
def course(db):
    return Course.objects.create(title="Matematika")


@pytest.fixture
def topics(course):
    return [Topic.objects.create(course=course, title=f"Mavzu {i}") for i in (1, 2)]


@pytest.fixture
def make_question(user, course):
    def _make(
        type=QuestionType.SINGLE,
        topic=None,
        difficulty=Difficulty.EASY,
        choices=(("A", True), ("B", False)),
        points=1,
        context=course,
    ):
        q = Question(owner=user, type=type, text="?", difficulty=difficulty, points=points)
        q.context = context
        q.topic = topic
        q.save()
        for i, (text, ok) in enumerate(choices):
            Choice.objects.create(question=q, text=text, is_correct=ok, order=i)
        return q

    return _make


@pytest.fixture
def make_quiz(user, course):
    def _make(**kwargs):
        kwargs.setdefault("title", "Test")
        quiz = Quiz(owner=user, **kwargs)
        quiz.context = course
        quiz.save()
        return quiz

    return _make
