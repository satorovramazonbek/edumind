import io
import time
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.courses.models import Course
from apps.questionbank import services
from apps.questionbank.models import ImportJob
from edumind_io import EdumindIOError, get_format
from quizkit.models import Question

from .conftest import BROKEN_ROWS, HEADER, VALID_ROWS, xlsx_bytes

pytestmark = pytest.mark.django_db


def test_import_questions_saves_all_types(course, topic, make_upload):
    report = services.import_questions(make_upload(), course, course.owner)
    assert report.ok and report.saved == 4

    questions = {q.text: q for q in Question.objects.for_context(course).with_choices()}
    single = questions["Poytaxt?"]
    assert single.type == "single" and single.difficulty == "easy"
    assert [(c.text, c.is_correct, c.order) for c in single.choices.all()] == [
        ("Samarqand", False, 1),
        ("Toshkent", True, 2),
    ]
    assert questions["Juft sonlar?"].points == Decimal("2.00")
    assert questions["Juft sonlar?"].explanation == "Izoh"
    assert questions["Yer yumaloq"].topic is None

    short = questions["2+2*2?"]
    assert short.accepted_answers == ["6", "olti"]
    assert short.matches_text_answer(" OLTI ")
    # "matematika" mavjud "Matematika" mavzusiga moslanadi, yangisi yaratiladi
    assert short.topic == topic
    assert set(course.topics.values_list("title", flat=True)) == {"Matematika", "Geografiya"}


def test_import_questions_dry_run_saves_nothing(course, make_upload):
    report = services.import_questions(make_upload(), course, course.owner, dry_run=True)
    assert report.dry_run and len(report.result.entries) == 4
    assert not Question.objects.exists()
    assert not course.topics.exists()


def test_import_questions_all_or_nothing(course, make_upload):
    report = services.import_questions(make_upload(VALID_ROWS + BROKEN_ROWS), course, course.owner)
    assert report.saved == 0 and [e.row for e in report.result.errors] == [6, 7]
    assert not Question.objects.exists()


@pytest.mark.parametrize(
    ("name", "content", "fmt"),
    [
        ("q.csv", b"text,A,B,correct\nSavol,a,b,A\n", "csv"),
        ("q.txt", b"Savol\nA. a\nB. b\nANSWER: B\n", "aiken"),
        ("q.gift", b"Savol {=a ~b}\n", "gift"),
        ("moodle.txt", b"Savol {=a ~b}\n", "gift"),  # Moodle GIFT'ni .txt qilib beradi
    ],
)
def test_import_other_formats(course, name, content, fmt):
    report = services.import_questions(SimpleUploadedFile(name, content), course, course.owner)
    assert report.saved == 1
    assert services.detect_import_format(SimpleUploadedFile(name, content)) == fmt


def test_extra_checks_on_import(course, make_upload):
    rows = [
        ["single", "Uzun mavzu", "x" * 201, "", 1, "", "a", "b", "", "A"],
        ["single", "Katta ball", "", "", 100000, "", "a", "b", "", "A"],
    ]
    report = services.import_questions(make_upload(rows), course, course.owner, dry_run=True)
    messages = [e.message for e in report.result.errors]
    assert "200 belgidan" in messages[0]
    assert "9999.99" in messages[1]


def test_broken_file_raises(course):
    upload = SimpleUploadedFile("q.xlsx", b"bu excel emas")
    with pytest.raises(EdumindIOError):
        services.import_questions(upload, course, course.owner)


@pytest.mark.parametrize(
    ("name", "size", "message"),
    [
        ("q.docx", 10, "qo'llab-quvvatlanmaydi"),
        ("q", 10, "qo'llab-quvvatlanmaydi"),
        ("q.xlsx", 0, "bo'sh"),
        ("q.xlsx", services.MAX_UPLOAD_SIZE + 1, "5 MB"),
    ],
)
def test_validate_upload(name, size, message):
    upload = SimpleUploadedFile(name, b"x")
    upload.size = size
    with pytest.raises(ValidationError, match=message):
        services.validate_upload(upload)


def test_import_job_flow(course, topic, make_upload):
    job = services.create_import_job(make_upload([*VALID_ROWS, *BROKEN_ROWS]), course, course.owner)
    assert job.status == ImportJob.Status.PREVIEW
    assert (job.total_rows, job.valid_rows, job.error_count) == (6, 4, 2)
    assert job.error_rows[0] == {"row": 6, "message": "Savol matni bo'sh"}
    assert job.new_topics == ["Geografiya"]
    assert job.format == "xlsx" and job.original_name == "savollar.xlsx"
    assert not Question.objects.exists()

    preview = services.preview_import_job(job)
    assert len(preview.result.entries) == 4

    assert services.confirm_import_job(job, course.owner) == 4
    job.refresh_from_db()
    assert job.status == ImportJob.Status.DONE and job.imported_count == 4
    assert Question.objects.for_context(course).count() == 4

    with pytest.raises(ValidationError, match="yakunlangan"):
        services.confirm_import_job(job, course.owner)


def test_create_import_job_rejects_unreadable_file(course):
    with pytest.raises(ValidationError, match="XLSX"):
        services.create_import_job(SimpleUploadedFile("q.xlsx", b"xx"), course, course.owner)
    assert not ImportJob.objects.exists()


def test_cancel_import_job(course, make_upload):
    job = services.create_import_job(make_upload(), course, course.owner)
    services.cancel_import_job(job)
    assert job.status == ImportJob.Status.CANCELLED
    with pytest.raises(ValidationError):
        services.confirm_import_job(job, course.owner)


def test_export_round_trip(course, make_upload):
    services.import_questions(make_upload(), course, course.owner)
    questions = Question.objects.for_context(course).order_by("id")
    export = services.export_questions(questions, "xlsx", "savollar")
    assert export.filename == "savollar.xlsx" and export.written == 4 and export.skipped == 0

    back = get_format("xlsx").read(io.BytesIO(export.content))
    assert [q.text for q in back] == [row[1] for row in VALID_ROWS]
    assert back[3].answers == ["6", "olti"] and back[3].topic == "Matematika"
    assert back[1].points == 2.0 and back[1].explanation == "Izoh"


def test_export_aiken_skips_unsupported(course, make_upload):
    services.import_questions(make_upload(), course, course.owner)
    export = services.export_questions(Question.objects.all(), "aiken", "s")
    assert (export.written, export.skipped) == (2, 2)
    assert export.filename == "s.txt"


def test_export_gift_keeps_all_types(course, make_upload):
    services.import_questions(make_upload(), course, course.owner)
    export = services.export_questions(Question.objects.order_by("pk"), "gift", "s")
    assert (export.written, export.skipped, export.filename) == (4, 0, "s.gift")
    back = get_format("gift").read(io.BytesIO(export.content))
    assert [q.text for q in back] == [row[1] for row in VALID_ROWS]
    assert [q.type for q in back] == [row[0] for row in VALID_ROWS]


def test_txt_gift_import_job(course):
    """Formati mazmunidan aniqlangan faylning saqlangan nusxasi ham to'g'ri o'qiladi."""
    upload = SimpleUploadedFile("moodle.txt", b"$CATEGORY: Yangi\n\nSavol {=a ~b}\n")
    job = services.create_import_job(upload, course, course.owner)
    assert (job.format, job.valid_rows, job.new_topics) == ("gift", 1, ["Yangi"])
    assert services.confirm_import_job(job, course.owner) == 1


def test_export_unknown_format(course):
    with pytest.raises(ValidationError):
        services.export_questions(Question.objects.none(), "pdf", "x")


@pytest.mark.parametrize("fmt", services.IMPORT_FORMATS)
def test_sample_file_is_importable(course, fmt):
    sample = services.sample_file(fmt)
    name = sample.filename
    report = services.import_questions(
        SimpleUploadedFile(name, sample.content), course, course.owner
    )
    assert report.ok and report.saved == sample.written


def test_sample_file_unknown_format():
    with pytest.raises(ValidationError):
        services.sample_file("pdf")


def test_import_500_rows_under_10_seconds(course):
    rows = [
        ["single", f"Savol {i}", f"Mavzu {i % 5}", "oson", 1, "", "a", "b", "c", "B"]
        for i in range(500)
    ]
    upload = SimpleUploadedFile("katta.xlsx", xlsx_bytes([HEADER, *rows]))
    start = time.perf_counter()
    report = services.import_questions(upload, course, course.owner)
    assert report.saved == 500
    assert time.perf_counter() - start < 10
    assert Course.objects.get(pk=course.pk).topics.count() == 5
