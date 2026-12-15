import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.courses.models import Course
from apps.questionbank.models import ImportJob
from quizkit.models import Question

from .conftest import BROKEN_ROWS, VALID_ROWS

pytestmark = pytest.mark.django_db


def url(name, course, *args):
    return reverse(f"questionbank:{name}", args=[course.pk, *args])


def question_data(type_="single", text="Yangi savol", choices=(("a", True), ("b", False)), **extra):
    data = {
        "type": type_,
        "text": text,
        "topic": "",
        "difficulty": "medium",
        "points": "1",
        "explanation": "",
        "choices-TOTAL_FORMS": str(max(len(choices), 4)),
        "choices-INITIAL_FORMS": "0",
        "choices-MIN_NUM_FORMS": "0",
        "choices-MAX_NUM_FORMS": "1000",
    }
    for i, (ctext, correct) in enumerate(choices):
        data[f"choices-{i}-text"] = ctext
        if correct:
            data[f"choices-{i}-is_correct"] = "on"
    data.update(extra)
    return data


class TestAccess:
    @pytest.mark.parametrize("name", ["list", "create", "import", "export", "sample"])
    def test_anonymous_redirected(self, client, course, name):
        resp = client.get(url(name, course))
        assert resp.status_code == 302 and reverse("accounts:login") in resp.url

    @pytest.mark.parametrize("name", ["list", "create", "import", "export", "sample"])
    def test_student_and_other_teacher_forbidden(
        self, client, course, student, other_teacher, name
    ):
        course.enroll(student)
        for user in (student, other_teacher):
            client.force_login(user)
            assert client.get(url(name, course)).status_code == 403

    def test_question_of_other_course_is_404(self, client, teacher, course, make_question):
        other = Course.objects.create(owner=teacher, title="Boshqa")
        q = make_question(context=other)
        client.force_login(teacher)
        assert client.get(url("update", course, q.pk)).status_code == 404
        assert client.post(url("delete", course, q.pk)).status_code == 404
        assert Question.objects.filter(pk=q.pk).exists()

    def test_course_page_links_to_bank(self, client, teacher, course):
        client.force_login(teacher)
        assert url("list", course) in client.get(course.get_absolute_url()).content.decode()


class TestList:
    def test_filters_and_search(self, client, teacher, course, topic, make_question):
        make_question("Ro'yxat uzunligi", difficulty="easy", topic=topic)
        make_question("Lug'at kaliti", difficulty="hard")
        client.force_login(teacher)

        def texts(**params):
            resp = client.get(url("list", course), params)
            return sorted(q.text for q in resp.context["questions"])

        assert texts() == ["Lug'at kaliti", "Ro'yxat uzunligi"]
        assert texts(q="uzunlig") == ["Ro'yxat uzunligi"]
        assert texts(topic=topic.pk) == ["Ro'yxat uzunligi"]
        assert texts(difficulty="hard") == ["Lug'at kaliti"]
        assert texts(type="short") == []

    def test_no_n_plus_one(
        self, client, teacher, course, topic, make_question, django_assert_max_num_queries
    ):
        for i in range(15):
            make_question(f"Savol {i}", topic=topic)
        client.force_login(teacher)
        client.get(url("list", course))  # ContentType keshini isitish
        with django_assert_max_num_queries(12):
            resp = client.get(url("list", course))
        assert len(resp.context["questions"]) == 15
        assert "Savol 14" in resp.content.decode()

    def test_pagination_keeps_filters(self, client, teacher, course, make_question):
        for i in range(25):
            make_question(f"Savol {i}", difficulty="easy")
        client.force_login(teacher)
        resp = client.get(url("list", course), {"difficulty": "easy", "page": 2})
        assert len(resp.context["questions"]) == 5
        assert "difficulty=easy" in resp.context["querystring"]
        assert "page" not in resp.context["querystring"]


class TestCreateUpdateDelete:
    def test_create_single(self, client, teacher, course, topic):
        client.force_login(teacher)
        data = question_data(
            choices=(("Samarqand", False), ("Toshkent", True), ("", False)), topic=topic.pk
        )
        resp = client.post(url("create", course), data)
        assert resp.status_code == 302 and resp.url == url("list", course)
        q = Question.objects.get()
        assert q.owner == teacher and q.context == course and q.topic == topic
        assert [(c.text, c.is_correct, c.order) for c in q.choices.all()] == [
            ("Samarqand", False, 1),
            ("Toshkent", True, 2),
        ]

    def test_save_and_new(self, client, teacher, course):
        client.force_login(teacher)
        resp = client.post(url("create", course), question_data(save_and_new="1"))
        assert resp.url == url("create", course)

    def test_create_short_marks_all_answers_correct(self, client, teacher, course):
        client.force_login(teacher)
        data = question_data("short", choices=(("6", False), ("olti", False)))
        client.post(url("create", course), data)
        q = Question.objects.get()
        assert q.accepted_answers == ["6", "olti"]

    @pytest.mark.parametrize(
        ("type_", "choices", "message"),
        [
            ("single", (("a", True), ("b", True)), "Aynan bitta"),
            ("single", (("a", True),), "Kamida 2 ta"),
            ("multiple", (("a", False), ("b", False)), "Kamida bitta"),
            ("short", (), "Qisqa javobli"),
        ],
    )
    def test_invalid_choices(self, client, teacher, course, type_, choices, message):
        client.force_login(teacher)
        resp = client.post(url("create", course), question_data(type_, choices=choices))
        assert resp.status_code == 200
        assert message in resp.content.decode()
        assert not Question.objects.exists()

    def test_topic_from_other_course_rejected(self, client, teacher, course):
        other = Course.objects.create(owner=teacher, title="Boshqa")
        foreign = other.topics.create(title="Begona")
        client.force_login(teacher)
        resp = client.post(url("create", course), question_data(topic=foreign.pk))
        assert resp.status_code == 200 and not Question.objects.exists()

    def test_update_and_delete_choice(self, client, teacher, course, make_question):
        q = make_question("Eski", choices=(("a", True), ("b", False), ("c", False)))
        a, b, c = q.choices.all()
        client.force_login(teacher)
        assert client.get(url("update", course, q.pk)).status_code == 200
        data = question_data(text="Yangi matn")
        data.update(
            {
                "choices-TOTAL_FORMS": "4",
                "choices-INITIAL_FORMS": "3",
                "choices-0-id": a.pk,
                "choices-0-text": "a",
                "choices-0-is_correct": "",
                "choices-1-id": b.pk,
                "choices-1-text": "b2",
                "choices-1-is_correct": "on",
                "choices-2-id": c.pk,
                "choices-2-text": "c",
                "choices-2-DELETE": "on",
                "choices-3-text": "",
            }
        )
        data.pop("choices-0-is_correct", None)
        resp = client.post(url("update", course, q.pk), data)
        assert resp.status_code == 302, resp.context and resp.context["formset"].errors
        q.refresh_from_db()
        assert q.text == "Yangi matn"
        assert [(ch.text, ch.is_correct) for ch in q.choices.all()] == [("a", False), ("b2", True)]

    def test_delete_question(self, client, teacher, course, make_question):
        q = make_question()
        client.force_login(teacher)
        assert client.get(url("delete", course, q.pk)).status_code == 200
        resp = client.post(url("delete", course, q.pk))
        assert resp.url == url("list", course)
        assert not Question.objects.exists()


class TestImport:
    def test_upload_preview_confirm(self, client, teacher, course, make_upload):
        client.force_login(teacher)
        assert client.get(url("import", course)).status_code == 200

        resp = client.post(url("import", course), {"file": make_upload(VALID_ROWS + BROKEN_ROWS)})
        job = ImportJob.objects.get()
        assert resp.url == url("import_preview", course, job.pk)

        page = client.get(resp.url)
        html = page.content.decode()
        assert (
            "Savol matni bo&#x27;sh" in html
            and "Harf xato" not in html.split("Import qilinadigan")[1]
        )
        assert "Bir javobli" in html and "Geografiya" in html
        assert len(page.context["entries"]) == 4

        resp = client.post(url("import_preview", course, job.pk), {"action": "confirm"})
        assert resp.url == url("list", course)
        assert Question.objects.for_context(course).count() == 4
        job.refresh_from_db()
        assert job.status == ImportJob.Status.DONE

        # Qayta tasdiqlash hech narsa qo'shmaydi
        client.post(url("import_preview", course, job.pk), {"action": "confirm"})
        assert Question.objects.count() == 4
        assert "yakunlangan" in client.get(url("import_preview", course, job.pk)).content.decode()

    def test_cancel(self, client, teacher, course, make_upload):
        client.force_login(teacher)
        client.post(url("import", course), {"file": make_upload()})
        job = ImportJob.objects.get()
        resp = client.post(url("import_preview", course, job.pk), {"action": "cancel"})
        assert resp.url == url("import", course)
        job.refresh_from_db()
        assert job.status == ImportJob.Status.CANCELLED and not Question.objects.exists()

    @pytest.mark.parametrize(
        ("upload", "message"),
        [
            (SimpleUploadedFile("q.xlsx", b"buzuq"), "XLSX"),
            (SimpleUploadedFile("q.pdf", b"%PDF"), "qo&#x27;llab-quvvatlanmaydi"),
        ],
    )
    def test_bad_file_shows_form_error(self, client, teacher, course, upload, message):
        client.force_login(teacher)
        resp = client.post(url("import", course), {"file": upload})
        assert resp.status_code == 200 and message in resp.content.decode()
        assert not ImportJob.objects.exists()

    def test_job_of_other_course_is_404(self, client, teacher, course, make_upload):
        other = Course.objects.create(owner=teacher, title="Boshqa")
        client.force_login(teacher)
        client.post(url("import", other), {"file": make_upload()})
        job = ImportJob.objects.get()
        assert client.get(url("import_preview", course, job.pk)).status_code == 404
        assert (
            client.post(url("import_preview", course, job.pk), {"action": "confirm"}).status_code
            == 404
        )

    def test_other_teacher_cannot_confirm(
        self, client, teacher, other_teacher, course, make_upload
    ):
        client.force_login(teacher)
        client.post(url("import", course), {"file": make_upload()})
        job = ImportJob.objects.get()
        client.force_login(other_teacher)
        resp = client.post(url("import_preview", course, job.pk), {"action": "confirm"})
        assert resp.status_code == 403 and not Question.objects.exists()


class TestExport:
    def test_export_xlsx_with_filter(self, client, teacher, course, make_question):
        make_question("Oson", difficulty="easy")
        make_question("Qiyin", difficulty="hard")
        client.force_login(teacher)
        resp = client.get(url("export", course), {"format": "csv", "difficulty": "easy"})
        assert resp.status_code == 200
        assert resp["Content-Type"].startswith("text/csv")
        assert 'filename="savollar_algoritmlar.csv"' in resp["Content-Disposition"]
        body = resp.content.decode("utf-8-sig")
        assert "Oson" in body and "Qiyin" not in body

    @pytest.mark.parametrize("fmt", ["xlsx", "aiken", "gift"])
    def test_export_formats(self, client, teacher, course, make_question, fmt):
        make_question()
        client.force_login(teacher)
        resp = client.get(url("export", course), {"format": fmt})
        assert resp.status_code == 200 and resp.content

    def test_unknown_format_404(self, client, teacher, course):
        client.force_login(teacher)
        assert client.get(url("export", course), {"format": "pdf"}).status_code == 404
        assert client.get(url("sample", course), {"format": "pdf"}).status_code == 404

    def test_sample(self, client, teacher, course):
        client.force_login(teacher)
        resp = client.get(url("sample", course), {"format": "xlsx"})
        assert resp.status_code == 200
        assert 'filename="savollar_namuna.xlsx"' in resp["Content-Disposition"]
