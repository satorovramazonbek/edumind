import random
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from quizkit.models import Answer, Attempt, Difficulty, Question, QuestionType, Quiz, QuizRule
from quizkit.selectors import (
    InsufficientQuestionsError,
    build_question_set,
    check_rules,
    choice_order,
    question_bank,
    validate_for_publish,
)
from quizkit.services import create_attempt, grade_attempt, preview_questions, set_manual_questions
from tests.testapp.models import Course

pytestmark = pytest.mark.django_db


def add_rule(quiz, topic=None, difficulty="", count=1):
    rule = QuizRule(quiz=quiz, difficulty=difficulty, count=count)
    rule.topic = topic
    rule.save()
    return rule


class TestModels:
    def test_default_scoring_from_settings(self, make_quiz):
        assert make_quiz().scoring == "all_or_nothing"

    def test_generic_relations(self, make_question, course, topics):
        q = make_question(topic=topics[0])
        assert q.context == course and q.topic == topics[0]
        assert list(Question.objects.for_context(course)) == [q]
        assert list(Question.objects.for_topic(topics[0])) == [q]
        assert list(Question.objects.for_topic(None)) == []  # faqat mavzusiz savollar
        assert Question.objects.for_topic(topics[1]).count() == 0

    def test_dates_validation(self, make_quiz):
        now = timezone.now()
        quiz = make_quiz(opens_at=now, closes_at=now - timedelta(hours=1))
        with pytest.raises(ValidationError):
            quiz.clean()

    def test_is_open(self, make_quiz):
        now = timezone.now()
        quiz = make_quiz(opens_at=now - timedelta(hours=1), closes_at=now + timedelta(hours=1))
        assert not quiz.is_open()  # e'lon qilinmagan
        quiz.is_published = True
        assert quiz.is_open()
        assert not quiz.is_open(now - timedelta(hours=2))
        assert not quiz.is_open(now + timedelta(hours=2))

    def test_str_and_question_count(self, make_quiz, make_question, topics):
        quiz = make_quiz()
        q = make_question()
        set_manual_questions(quiz, [q.pk])
        assert quiz.question_count == 1
        rq = make_quiz(selection_mode=Quiz.Selection.RANDOM)
        rule = add_rule(rq, topics[0], Difficulty.EASY, 3)
        assert rq.question_count == 3
        assert str(rule) == "Mavzu 1: 3 ta (Oson)"
        assert "istalgan" in str(add_rule(rq))
        assert str(q) == "?"


class TestSelection:
    def test_manual_order_kept_without_shuffle(self, make_quiz, make_question):
        quiz = make_quiz(shuffle=False)
        qs = [make_question() for _ in range(3)]
        set_manual_questions(quiz, [qs[2].pk, qs[0].pk, qs[1].pk])
        assert build_question_set(quiz) == [qs[2], qs[0], qs[1]]

    def test_manual_shuffle(self, make_quiz, make_question):
        quiz = make_quiz(shuffle=True)
        qs = [make_question() for _ in range(6)]
        set_manual_questions(quiz, [q.pk for q in qs])
        result = build_question_set(quiz, random.Random(1))
        assert sorted(q.pk for q in result) == sorted(q.pk for q in qs)
        assert result != qs

    def test_random_rules(self, make_quiz, make_question, topics):
        t1, t2 = topics
        easy1 = [make_question(topic=t1, difficulty=Difficulty.EASY) for _ in range(5)]
        med1 = [make_question(topic=t1, difficulty=Difficulty.MEDIUM) for _ in range(3)]
        make_question(topic=t2, difficulty=Difficulty.EASY)
        quiz = make_quiz(selection_mode=Quiz.Selection.RANDOM)
        add_rule(quiz, t1, Difficulty.EASY, 3)
        add_rule(quiz, t1, Difficulty.MEDIUM, 2)
        result = build_question_set(quiz, random.Random(0))
        assert len(result) == 5 and len(set(result)) == 5
        assert sum(q in easy1 for q in result) == 3
        assert sum(q in med1 for q in result) == 2

    def test_overlapping_rules_do_not_repeat(self, make_quiz, make_question, topics):
        for _ in range(3):
            make_question(topic=topics[0])
        quiz = make_quiz(selection_mode=Quiz.Selection.RANDOM)
        add_rule(quiz, topics[0], count=2)
        add_rule(quiz, None, count=1)  # istalgan mavzu
        assert len(set(build_question_set(quiz))) == 3
        assert check_rules(quiz) == []

    def test_insufficient_questions(self, make_quiz, make_question, topics):
        make_question(topic=topics[0])
        quiz = make_quiz(selection_mode=Quiz.Selection.RANDOM)
        add_rule(quiz, topics[0], count=2)
        problems = check_rules(quiz)
        assert len(problems) == 1 and problems[0].available == 1
        with pytest.raises(InsufficientQuestionsError, match="faqat 1 ta"):
            build_question_set(quiz)

    def test_bank_limited_to_context(self, make_quiz, make_question):
        other = Course.objects.create(title="Boshqa")
        mine = make_question()
        make_question(context=other)
        quiz = make_quiz()
        assert list(question_bank(quiz)) == [mine]

    def test_validate_for_publish(self, make_quiz, make_question, topics):
        manual = make_quiz()
        assert validate_for_publish(manual) == ["Testga kamida bitta savol qo'shing."]
        set_manual_questions(manual, [make_question().pk])
        assert validate_for_publish(manual) == []

        rq = make_quiz(selection_mode=Quiz.Selection.RANDOM)
        assert "qoida" in validate_for_publish(rq)[0]
        add_rule(rq, topics[1], count=1)
        assert "faqat 0 ta" in validate_for_publish(rq)[0]

    def test_choice_order(self, make_question):
        q = make_question(choices=[(str(i), i == 0) for i in range(8)])
        ids = [c.pk for c in q.choices.all()]
        assert choice_order(q, shuffle=False) == ids
        shuffled = choice_order(q, shuffle=True, rng=random.Random(3))
        assert sorted(shuffled) == ids and shuffled != ids
        tf = make_question(
            type=QuestionType.TRUE_FALSE, choices=[("To'g'ri", True), ("Noto'g'ri", False)]
        )
        assert choice_order(tf, shuffle=True) == [c.pk for c in tf.choices.all()]

    def test_preview(self, make_quiz, make_question):
        quiz = make_quiz()
        q = make_question()
        set_manual_questions(quiz, [q.pk])
        [(question, choices)] = preview_questions(quiz)
        assert question == q and {c.text for c in choices} == {"A", "B"}


class TestAttemptGrading:
    def _answer(self, attempt, question, correct=True, text=""):
        a = Answer.objects.create(attempt=attempt, question=question, text_answer=text)
        a.selected_choices.set(question.choices.filter(is_correct=correct))
        return a

    def test_create_and_grade(self, make_quiz, make_question, user):
        quiz = make_quiz(scoring="negative")
        q1, q2 = make_question(points=2), make_question(points=2)
        short = make_question(type=QuestionType.SHORT, choices=[("42", True)])
        set_manual_questions(quiz, [q1.pk, q2.pk, short.pk])

        attempt = create_attempt(quiz, user)
        assert attempt.max_score == Decimal(5)
        assert sorted(attempt.question_order) == sorted([q1.pk, q2.pk, short.pk])
        assert set(attempt.choice_order) == {str(q1.pk), str(q2.pk), str(short.pk)}

        self._answer(attempt, q1, correct=True)
        self._answer(attempt, q2, correct=False)
        Answer.objects.create(attempt=attempt, question=short, text_answer=" 42 ")
        grade_attempt(attempt)
        assert attempt.status == Attempt.Status.SUBMITTED and attempt.finished_at
        assert attempt.score == Decimal("2.50")  # 2 - 0.5 + 1

    def test_manual_override_and_total_not_negative(self, make_quiz, make_question, user):
        quiz = make_quiz(scoring="negative")
        q = make_question()
        set_manual_questions(quiz, [q.pk])
        attempt = create_attempt(quiz, user)
        answer = self._answer(attempt, q, correct=False)
        grade_attempt(attempt)
        assert attempt.score == Decimal(0)  # -0.25 -> 0
        answer.refresh_from_db()
        answer.manual_override = Decimal("0.75")
        answer.save()
        grade_attempt(attempt)
        assert attempt.score == Decimal("0.75")


class TestPackageViews:
    def test_list_and_detail(self, client, user, make_quiz):
        hidden = make_quiz(title="Yashirin")
        shown = make_quiz(title="Ochiq", is_published=True)
        client.force_login(user)
        content = client.get(reverse("quizkit:quiz_list")).content.decode()
        assert "Ochiq" in content and "Yashirin" not in content
        assert client.get(reverse("quizkit:quiz_detail", args=[shown.pk])).status_code == 200
        assert client.get(reverse("quizkit:quiz_detail", args=[hidden.pk])).status_code == 404


class TestPublish:
    def test_publish_validates_and_sends_signal(self, make_quiz, make_question):
        from quizkit.services import PublishError, publish_quiz, unpublish_quiz
        from quizkit.signals import quiz_published

        received = []

        def handler(sender, quiz, **kw):
            received.append(quiz)

        quiz_published.connect(handler)
        try:
            quiz = make_quiz()
            with pytest.raises(PublishError):
                publish_quiz(quiz)
            set_manual_questions(quiz, [make_question().pk])
            publish_quiz(quiz)
            publish_quiz(quiz)  # qayta e'lon — signal takrorlanmaydi
            assert quiz.is_published and received == [quiz]
            unpublish_quiz(quiz)
            assert not Quiz.objects.get(pk=quiz.pk).is_published
        finally:
            quiz_published.disconnect(handler)

    def test_attempt_graded_signal(
        self, make_quiz, make_question, user, django_capture_on_commit_callbacks
    ):
        from quizkit.signals import attempt_graded

        received = []
        attempt_graded.connect(lambda sender, attempt, **kw: received.append(attempt), weak=False)
        quiz = make_quiz()
        set_manual_questions(quiz, [make_question().pk])
        attempt = create_attempt(quiz, user)
        with django_capture_on_commit_callbacks(execute=True):
            grade_attempt(attempt)
        assert received == [attempt]


def test_deleting_topic_detaches_questions_and_drops_rules(make_quiz, make_question, topics):
    q = make_question(topic=topics[0])
    quiz = make_quiz(selection_mode=Quiz.Selection.RANDOM)
    add_rule(quiz, topics[0], count=1)
    keep = add_rule(quiz, topics[1], count=1)
    topics[0].delete()
    q.refresh_from_db()
    assert q.topic_id is None
    assert list(quiz.rules.all()) == [keep]
