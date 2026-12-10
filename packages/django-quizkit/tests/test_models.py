from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured, ValidationError

from quizkit.conf import get_topic_model
from quizkit.models import Choice, Difficulty, Question, QuestionType
from quizkit.utils import normalize_answer
from tests.testapp.models import Course, Tag, Topic

pytestmark = pytest.mark.django_db


@pytest.fixture
def teacher():
    return get_user_model().objects.create_user(username="teacher", password="x")


@pytest.fixture
def course():
    return Course.objects.create(title="Python")


@pytest.fixture
def topic(course):
    return Topic.objects.create(course=course, title="Ro'yxatlar")


def make_question(owner, *choices, **kwargs):
    question = Question.objects.create(owner=owner, text=kwargs.pop("text", "Savol"), **kwargs)
    for order, (text, correct) in enumerate(choices):
        Choice.objects.create(question=question, text=text, is_correct=correct, order=order)
    return question


def test_defaults_and_str(teacher):
    q = Question.objects.create(owner=teacher, text="  Juda   uzun " + "matn " * 20)
    assert q.type == QuestionType.SINGLE
    assert q.difficulty == Difficulty.MEDIUM
    assert q.points == Decimal("1")
    assert str(q).startswith("Juda uzun matn") and str(q).endswith("...")
    assert str(Question(text="Qisqa")) == "Qisqa"


def test_values_match_edumind_io_strings():
    # web qatlami edumind-io DTO qiymatlarini to'g'ridan-to'g'ri ishlatadi
    assert set(QuestionType.values) == {"single", "multiple", "true_false", "short"}
    assert set(Difficulty.values) == {"easy", "medium", "hard"}


def test_generic_context_and_topic(teacher, course, topic):
    q = Question.objects.create(owner=teacher, text="Q", context=course, topic=topic)
    q.refresh_from_db()
    assert q.context == course
    assert q.topic == topic
    q.full_clean()


def test_queryset_filters(teacher, course, topic):
    other_course = Course.objects.create(title="Boshqa")
    other_topic = Topic.objects.create(course=course, title="Lug'atlar")
    q1 = Question.objects.create(
        owner=teacher, text="Ro'yxat uzunligi", context=course, topic=topic
    )
    q2 = Question.objects.create(
        owner=teacher, text="Lug'at kaliti", context=course, topic=other_topic
    )
    q3 = Question.objects.create(owner=teacher, text="Mavzusiz", context=other_course)

    assert set(Question.objects.for_context(course)) == {q1, q2}
    assert list(Question.objects.for_topic(topic)) == [q1]
    assert list(Question.objects.for_topic(None)) == [q3]
    assert set(Question.objects.for_topics([topic, other_topic])) == {q1, q2}
    assert not Question.objects.for_topics([]).exists()
    assert list(Question.objects.search("uzunlig")) == [q1]
    assert Question.objects.search("  ").count() == 3


def test_with_choices_avoids_n_plus_one(teacher, django_assert_num_queries):
    for i in range(5):
        make_question(teacher, (f"a{i}", True), (f"b{i}", False))
    with django_assert_num_queries(2):
        rows = [(q.owner.username, len(q.correct_choices)) for q in Question.objects.with_choices()]
    assert rows == [("teacher", 1)] * 5


def test_choices_are_ordered(teacher):
    q = Question.objects.create(owner=teacher, text="Q")
    Choice.objects.create(question=q, text="ikkinchi", order=2)
    Choice.objects.create(question=q, text="birinchi", order=1)
    assert [str(c) for c in q.choices.all()] == ["birinchi", "ikkinchi"]


def test_short_answer_matching(teacher):
    q = make_question(
        teacher, ("Toshkent", True), ("O‘zbekiston poytaxti", True), type=QuestionType.SHORT
    )
    assert q.accepted_answers == ["Toshkent", "O‘zbekiston poytaxti"]
    assert q.matches_text_answer("  toshkent ")
    assert q.matches_text_answer("o'zbekiston   POYTAXTI")
    assert not q.matches_text_answer("Samarqand")
    assert not q.matches_text_answer("")


def test_accepted_answers_only_for_short(teacher):
    q = make_question(teacher, ("a", True), ("b", False))
    assert q.accepted_answers == []
    assert not q.matches_text_answer("a")


def test_normalize_answer():
    assert normalize_answer(None) == ""
    assert normalize_answer(" Oʻzbek  TILI ") == "o'zbek tili"


@pytest.mark.parametrize(
    ("qtype", "choices", "expected"),
    [
        (QuestionType.SINGLE, [("a", True), ("b", False)], []),
        (QuestionType.MULTIPLE, [("a", True), ("b", True), ("c", False)], []),
        (QuestionType.TRUE_FALSE, [("To'g'ri", False), ("Noto'g'ri", True)], []),
        (QuestionType.SHORT, [("6", True), ("olti", True)], []),
        (QuestionType.SINGLE, [("a", True)], ["Kamida 2 ta"]),
        (QuestionType.SINGLE, [("a", True), ("b", True)], ["Aynan bitta"]),
        (QuestionType.SINGLE, [("a", True), (" ", False)], ["Bo'sh"]),
        (QuestionType.SINGLE, [("a", True), ("A", False)], ["takrorlangan"]),
        (QuestionType.MULTIPLE, [("a", False), ("b", False)], ["Kamida bitta"]),
        (QuestionType.TRUE_FALSE, [("a", True), ("b", False), ("c", False)], ["aynan 2 ta"]),
        (QuestionType.SHORT, [], ["Qisqa javobli"]),
        (QuestionType.SHORT, [("6", True), ("7", False)], ["Qisqa javobli"]),
    ],
)
def test_choice_errors(teacher, qtype, choices, expected):
    q = make_question(teacher, *choices, type=qtype)
    errors = q.choice_errors()
    assert len(errors) == len(expected), errors
    for message, error in zip(expected, errors, strict=True):
        assert message in error
    # saqlanmagan variantlar bilan ham ishlaydi (formset uchun)
    unsaved = [Choice(text=t, is_correct=c) for t, c in choices]
    assert q.choice_errors(unsaved) == errors


def test_points_must_be_positive(teacher):
    q = Question(owner=teacher, text="Q", points=Decimal("0"))
    with pytest.raises(ValidationError) as exc:
        q.full_clean()
    assert "points" in exc.value.message_dict


def test_clean_rejects_wrong_topic_model(teacher):
    tag = Tag.objects.create(name="x")
    q = Question(owner=teacher, text="Q", topic=tag)
    with pytest.raises(ValidationError, match="testapp.Topic"):
        q.full_clean()


def test_clean_rejects_half_filled_generic_keys(teacher, topic, course):
    q = Question(owner=teacher, text="Q", topic=topic)
    q.topic_id = None
    with pytest.raises(ValidationError, match="birga"):
        q.full_clean()
    q = Question(owner=teacher, text="Q", context=course)
    q.context_id = None
    with pytest.raises(ValidationError, match="birga"):
        q.full_clean()


def test_clean_without_topic_model(settings, teacher, topic):
    settings.QUIZKIT = {"TOPIC_MODEL": None}
    assert get_topic_model() is None
    q = Question(owner=teacher, text="Q", topic=topic)
    with pytest.raises(ValidationError, match="sozlanmagan"):
        q.full_clean()


def test_bad_topic_model_setting(settings):
    settings.QUIZKIT = {"TOPIC_MODEL": "testapp.Missing"}
    with pytest.raises(ImproperlyConfigured):
        get_topic_model()


def test_deleting_topic_keeps_questions(teacher, topic, course):
    q = Question.objects.create(owner=teacher, text="Q", context=course, topic=topic)
    topic.delete()
    q.refresh_from_db()
    assert q.topic_ct_id is None and q.topic_id is None


def test_deleting_question_deletes_choices(teacher):
    q = make_question(teacher, ("a", True), ("b", False))
    q.delete()
    assert not Choice.objects.exists()
