"""courses <-> django-quizkit: savollar kursga va mavzuga GenericForeignKey orqali ulanadi."""

import pytest

from apps.courses.models import Course, Topic
from quizkit.models import Question

pytestmark = pytest.mark.django_db


@pytest.fixture
def course(django_user_model):
    teacher = django_user_model.objects.create_user(email="t@example.com", password="x")
    return Course.objects.create(owner=teacher, title="Python")


def test_question_belongs_to_course_and_topic(course):
    topic = Topic.objects.create(course=course, title="Ro'yxatlar")
    q = Question.objects.create(owner=course.owner, text="Q", context=course, topic=topic)
    q.full_clean()
    assert list(course.questions.all()) == [q]
    assert list(Question.objects.for_topic(topic)) == [q]


def test_deleting_topic_keeps_question(course):
    topic = Topic.objects.create(course=course, title="Ro'yxatlar")
    q = Question.objects.create(owner=course.owner, text="Q", context=course, topic=topic)
    topic.delete()
    q.refresh_from_db()
    assert q.topic is None


def test_deleting_course_deletes_questions(course):
    Question.objects.create(owner=course.owner, text="Q", context=course)
    course.delete()
    assert not Question.objects.exists()
