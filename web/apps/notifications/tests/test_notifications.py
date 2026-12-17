from datetime import datetime
from decimal import Decimal

import pytest
from django.apps import apps
from django.core import mail
from django.http import QueryDict
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.assessment import services as assessment
from apps.notifications import services
from apps.notifications.channels import EmailChannel, get_channel
from apps.notifications.models import Notification
from quizkit.models import Attempt, Choice, Question, Quiz
from quizkit.services import create_attempt, publish_quiz, set_manual_questions, unpublish_quiz

pytestmark = pytest.mark.django_db

IN_APP, EMAIL = Notification.Channel.IN_APP, Notification.Channel.EMAIL


@pytest.fixture
def enrolled(course, student):
    course.students.add(student)
    return student


@pytest.fixture
def question(teacher, course):
    q = Question.objects.create(owner=teacher, context=course, text="2 + 2 = ?")
    Choice.objects.create(question=q, text="4", is_correct=True, order=1)
    Choice.objects.create(question=q, text="5", is_correct=False, order=2)
    return q


@pytest.fixture
def quiz(teacher, course, question):
    q = Quiz.objects.create(
        owner=teacher, context=course, title="Bo'sh o'rin & <b>", scoring="all_or_nothing"
    )
    set_manual_questions(q, [question.pk])
    return q


@pytest.fixture
def notification(student):
    services.notify([student], event="quiz_published", title="Yangi test", url="/courses/")
    return Notification.objects.inbox(student).get()


@pytest.fixture
def broken_email(settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    settings.EMAIL_HOST = "127.0.0.1"
    settings.EMAIL_PORT = 1


class TestQuizPublished:
    def test_students_get_both_channels(self, quiz, course, enrolled, make_user, teacher):
        outsider = make_user(Role.STUDENT)
        publish_quiz(quiz)
        sent = Notification.objects.all()
        assert {(n.user, n.channel) for n in sent} == {(enrolled, IN_APP), (enrolled, EMAIL)}
        assert all(n.sent_at and not n.is_read for n in sent)
        assert sent[0].url == reverse("quizzes:detail", args=[course.pk, quiz.pk])
        assert not outsider.notifications.exists()

        assert [m.to for m in mail.outbox] == [[enrolled.email]]
        assert mail.outbox[0].subject == "EduMind: Yangi test: Bo'sh o'rin & <b>"
        assert f"http://localhost:8000{sent[0].url}" in mail.outbox[0].body
        assert "&#x27;" not in mail.outbox[0].body

    def test_publish_button_notifies(self, client, quiz, course, teacher, enrolled):
        client.force_login(teacher)
        client.post(reverse("quizzes:publish", args=[course.pk, quiz.pk]), {"action": "publish"})
        assert Notification.objects.inbox(enrolled).count() == 1

    def test_body_has_dates_and_time_limit(self, quiz, enrolled):
        quiz.opens_at = timezone.make_aware(datetime(2027, 1, 5, 9, 0))
        quiz.closes_at = timezone.make_aware(datetime(2027, 1, 6, 18, 30))
        quiz.time_limit_min = 20
        quiz.save()
        publish_quiz(quiz)
        body = Notification.objects.inbox(enrolled).get().body
        assert "Ochiladi: 05.01.2027 09:00. Yopiladi: 06.01.2027 18:30. Vaqt: 20 daqiqa." in body

    def test_republish_notifies_only_new_students(self, quiz, course, enrolled, make_user):
        publish_quiz(quiz)
        unpublish_quiz(quiz)
        newcomer = make_user(Role.STUDENT)
        course.students.add(newcomer)
        publish_quiz(quiz)
        assert Notification.objects.inbox(enrolled).count() == 1
        assert Notification.objects.inbox(newcomer).count() == 1

    def test_inactive_student_is_skipped(self, quiz, enrolled):
        enrolled.is_active = False
        enrolled.save()
        publish_quiz(quiz)
        assert not Notification.objects.exists()

    def test_quiz_without_course_is_ignored(self, quiz, enrolled):
        quiz.context = None
        services.notify_quiz_published(quiz)
        services.notify_attempt_graded(Attempt(quiz=quiz, user=enrolled))
        assert not Notification.objects.exists()


class TestAttemptGraded:
    def test_result_is_sent_after_submit(
        self, quiz, enrolled, question, django_capture_on_commit_callbacks
    ):
        attempt = create_attempt(quiz, enrolled)
        right = question.choices.get(is_correct=True)
        with django_capture_on_commit_callbacks(execute=True):
            assessment.submit_attempt(attempt, QueryDict(f"q-{question.pk}={right.pk}"))
        note = Notification.objects.inbox(enrolled).get()
        assert note.event == Notification.Event.ATTEMPT_GRADED
        assert note.body == "Ball: 1 / 1 (100%)."
        assert note.url == reverse("assessment:result", args=[attempt.pk])
        assert len(mail.outbox) == 1

    def test_expired_attempt_is_explained(self, quiz, enrolled):
        attempt = create_attempt(quiz, enrolled)
        attempt.status, attempt.score = Attempt.Status.EXPIRED, Decimal("0")
        services.notify_attempt_graded(attempt)
        body = Notification.objects.inbox(enrolled).get().body
        assert body == "Vaqt tugagani uchun test avtomatik topshirildi. Ball: 0 / 1 (0%)."


class TestFailures:
    def test_email_failure_does_not_stop_publishing(self, quiz, enrolled, broken_email):
        publish_quiz(quiz)
        quiz.refresh_from_db()
        assert quiz.is_published
        assert enrolled.notifications.get(channel=IN_APP).sent_at
        assert enrolled.notifications.get(channel=EMAIL).sent_at is None

    def test_one_bad_email_does_not_stop_others(self, quiz, course, make_user, monkeypatch):
        users = [make_user(Role.STUDENT) for _ in range(3)]
        course.students.add(*users)
        build = EmailChannel.build_message

        def flaky(self, notification, connection):
            if notification.user == users[1]:
                raise ValueError("yomon manzil")
            return build(self, notification, connection)

        monkeypatch.setattr(EmailChannel, "build_message", flaky)
        publish_quiz(quiz)
        assert {m.to[0] for m in mail.outbox} == {users[0].email, users[2].email}
        failed = Notification.objects.get(channel=EMAIL, sent_at=None)
        assert failed.user == users[1]

    def test_receiver_errors_are_only_logged(self, quiz, enrolled, monkeypatch, caplog):
        def boom(*args, **kwargs):
            raise RuntimeError("xato")

        monkeypatch.setattr(services, "notify", boom)
        publish_quiz(quiz)
        quiz.refresh_from_db()
        assert quiz.is_published
        assert "xabar yuborilmadi" in caplog.text
        with caplog.at_level("ERROR"):
            from apps.notifications.receivers import on_attempt_graded

            on_attempt_graded(sender=Attempt, attempt=create_attempt(quiz, enrolled))
        assert "Natija haqida" in caplog.text

    def test_newline_in_title(self, student):
        services.notify([student], event="quiz_published", title="Bir\nikki")
        assert mail.outbox[0].subject == "EduMind: Bir ikki"


class TestChannels:
    def test_settings_choose_channels(self, settings, student):
        settings.NOTIFICATION_CHANNELS = ["in_app"]
        services.notify([student], event="quiz_published", title="T")
        assert student.notifications.get().channel == IN_APP
        assert mail.outbox == []

    def test_unknown_channel(self, settings):
        with pytest.raises(ValueError, match="telegramm.*email, in_app"):
            get_channel("telegramm")
        settings.NOTIFICATION_CHANNELS = ["telegramm"]
        with pytest.raises(ValueError):
            apps.get_app_config("notifications").ready()


class TestPages:
    def test_list_shows_only_own_in_app(self, client, student, make_user, notification):
        services.notify([make_user(Role.STUDENT)], event="quiz_published", title="BEGONA")
        client.force_login(student)
        response = client.get(reverse("notifications:list"))
        assert list(response.context["notifications"]) == [notification]
        assert "BEGONA" not in response.content.decode()

    def test_badge_counts_unread(self, client, student, notification):
        client.force_login(student)
        badge = "ta o'qilmagan"
        assert badge in client.get(reverse("courses:list")).content.decode()
        client.post(reverse("notifications:read_all"))
        assert badge not in client.get(reverse("courses:list")).content.decode()

    def test_open_marks_read_and_redirects(self, client, student, notification):
        client.force_login(student)
        url = reverse("notifications:open", args=[notification.pk])
        for _ in range(2):
            assert client.post(url).url == "/courses/"
        notification.refresh_from_db()
        assert notification.is_read
        assert client.get(url).status_code == 405

    def test_cannot_open_foreign_notification(self, client, make_user, notification):
        client.force_login(make_user(Role.STUDENT))
        url = reverse("notifications:open", args=[notification.pk])
        assert client.post(url).status_code == 404
        notification.refresh_from_db()
        assert not notification.is_read

    def test_pagination_and_empty_state(self, client, student):
        client.force_login(student)
        url = reverse("notifications:list")
        assert "Hali xabar yo'q" in client.get(url).content.decode()
        for i in range(21):
            services.notify([student], event="quiz_published", title=f"Test {i}")
        assert len(client.get(url, {"page": 2}).context["notifications"]) == 1

    def test_login_required(self, client):
        assert client.get(reverse("notifications:list")).status_code == 302


class TestApi:
    def test_list_and_filter(self, student, make_user, notification):
        services.notify([make_user(Role.STUDENT)], event="quiz_published", title="BEGONA")
        api = APIClient()
        url = reverse("api:notifications")
        assert api.get(url).status_code == 401
        api.force_authenticate(student)
        data = api.get(url).json()
        assert [n["title"] for n in data["results"]] == ["Yangi test"]
        assert data["results"][0]["is_read"] is False
        assert api.get(url, {"is_read": "true"}).json()["count"] == 0
