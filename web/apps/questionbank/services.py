"""Savollar banki servis qatlami (Facade).

View'lar fayl formatlari, ``edumind-io`` va ``quizkit`` tafsilotlarini bilmaydi — faqat shu
moduldagi funksiyalarni chaqiradi:

* :func:`import_questions` — faylni o'qish, tekshirish va (``dry_run=False`` bo'lsa) saqlash;
* :func:`create_import_job` / :func:`confirm_import_job` — ko'rib chiqish sahifasi bilan import;
* :func:`export_questions` — savollarni XLSX/CSV/Aiken/GIFT fayliga yozish.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import QuerySet

from apps.core.export import ExportFile
from apps.courses.models import Course, Topic
from edumind_io import (
    BaseImporter,
    ChoiceDTO,
    Difficulty,
    EdumindIOError,
    ImportReport,
    ParseResult,
    QuestionDTO,
    QuestionType,
    detect_format,
    get_format,
)
from edumind_io.validation import normalize
from quizkit.models import Choice, Question

from .models import ImportJob

MAX_UPLOAD_SIZE = 5 * 1024 * 1024  # 5 MB
IMPORT_FORMATS = ("xlsx", "csv", "aiken", "gift")
EXPORT_FORMATS = ("xlsx", "csv", "aiken", "gift")
MAX_POINTS = Decimal("9999.99")
TOPIC_TITLE_MAX = Topic._meta.get_field("title").max_length

CONTENT_TYPES = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv; charset=utf-8",
    "aiken": "text/plain; charset=utf-8",
    "gift": "text/plain; charset=utf-8",
}
EXPORT_EXTENSIONS = {"xlsx": "xlsx", "csv": "csv", "aiken": "txt", "gift": "gift"}


def allowed_extensions() -> list[str]:
    return sorted({ext for name in IMPORT_FORMATS for ext in get_format(name).extensions})


def detect_import_format(file) -> str:
    """Yuklangan fayl formati (``.txt`` — mazmuniga qarab). Ruxsat etilmagan: ValidationError."""
    try:
        adapter = detect_format(file.name, file)
    except EdumindIOError:
        adapter = None
    if adapter is None or adapter.name not in IMPORT_FORMATS:
        allowed = ", ".join(f".{e}" for e in allowed_extensions())
        raise ValidationError(f"Bu fayl turi qo'llab-quvvatlanmaydi. Ruxsat etilgan: {allowed}")
    return adapter.name


def validate_upload(uploaded) -> str:
    """Yuklangan faylning hajmi va turini serverda tekshiradi; format nomini qaytaradi."""
    if uploaded.size > MAX_UPLOAD_SIZE:
        raise ValidationError("Fayl hajmi 5 MB dan oshmasligi kerak.")
    if uploaded.size == 0:
        raise ValidationError("Fayl bo'sh.")
    return detect_import_format(uploaded)


# ---------- DTO <-> model ----------


def to_points(value: float) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def question_to_dto(question: Question) -> QuestionDTO:
    """quizkit savolini edumind-io DTO'siga aylantiradi (eksport uchun)."""
    choices = list(question.choices.all())
    dto = QuestionDTO(
        text=question.text,
        type=QuestionType(question.type),
        topic=str(question.topic) if question.topic else "",
        difficulty=Difficulty(question.difficulty),
        explanation=question.explanation,
        points=float(question.points),
    )
    if question.is_short:
        dto.answers = [c.text for c in choices if c.is_correct]
    else:
        dto.choices = [ChoiceDTO(c.text, c.is_correct) for c in choices]
    return dto


class TopicResolver:
    """Fayldagi mavzu nomini kurs mavzusiga moslaydi (katta-kichik harf va apostrofga qaramay)."""

    def __init__(self, course: Course):
        self.course = course
        self.topics = {normalize(t.title): t for t in course.topics.all()}

    def is_new(self, name: str) -> bool:
        return bool(name.strip()) and normalize(name) not in self.topics

    def get_or_create(self, name: str) -> Topic | None:
        if not name.strip():
            return None
        key = normalize(name)
        if key not in self.topics:
            self.topics[key] = Topic.objects.create(course=self.course, title=name.strip())
        return self.topics[key]


class CourseQuestionImporter(BaseImporter):
    """edumind-io import skeletining EduMind'dagi davomi: faqat tekshirish va saqlash qadamlari."""

    def __init__(self, fmt: str, course: Course, user, *, allow_partial: bool = False):
        super().__init__(fmt)
        self.course = course
        self.user = user
        self.allow_partial = allow_partial
        self.topics = TopicResolver(course)

    def check(self, question: QuestionDTO) -> list[str]:
        errors = []
        if len(question.topic.strip()) > TOPIC_TITLE_MAX:
            errors.append(f"Mavzu nomi {TOPIC_TITLE_MAX} belgidan oshmasligi kerak")
        if to_points(question.points) > MAX_POINTS:
            errors.append(f"Ball {MAX_POINTS} dan oshmasligi kerak")
        return errors

    @transaction.atomic
    def save(self, questions: list[QuestionDTO]) -> int:
        context_ct = ContentType.objects.get_for_model(Course)
        topic_ct = ContentType.objects.get_for_model(Topic)
        objects = []
        for dto in questions:
            topic = self.topics.get_or_create(dto.topic)
            objects.append(
                Question(
                    owner=self.user,
                    context_ct=context_ct,
                    context_id=self.course.pk,
                    topic_ct=topic_ct if topic else None,
                    topic_id=topic.pk if topic else None,
                    type=dto.type.value,
                    text=dto.text.strip(),
                    difficulty=dto.difficulty.value,
                    explanation=dto.explanation.strip(),
                    points=to_points(dto.points),
                )
            )
        created = Question.objects.bulk_create(objects)

        choices = []
        for question, dto in zip(created, questions, strict=True):
            if dto.type is QuestionType.SHORT:
                items = [(answer, True) for answer in dto.answers if answer.strip()]
            else:
                items = [(c.text, c.is_correct) for c in dto.choices]
            choices += [
                Choice(question=question, text=text.strip(), is_correct=correct, order=order)
                for order, (text, correct) in enumerate(items, start=1)
            ]
        Choice.objects.bulk_create(choices)
        return len(created)


def import_questions(
    file, course: Course, user, *, fmt: str | None = None, dry_run: bool = False
) -> ImportReport:
    """Fayldan savollarni import qiladi (Facade). Xato qator bo'lsa hech narsa saqlanmaydi.

    ``fmt`` berilmasa, fayl nomidan aniqlanadi. Faylni o'qib bo'lmasa ``EdumindIOError``.
    """
    fmt = fmt or detect_import_format(file)
    return CourseQuestionImporter(fmt, course, user).run(file, dry_run=dry_run)


# ---------- Ko'rib chiqish sahifasi bilan import ----------


@dataclass
class ImportPreview:
    job: ImportJob
    result: ParseResult


def _errors_to_json(result: ParseResult) -> list[dict]:
    return [{"row": e.row, "message": e.message} for e in result.errors]


def create_import_job(uploaded, course: Course, user) -> ImportJob:
    """Faylni saqlaydi va tekshiradi (hech narsa import qilinmaydi).

    Faylni umuman o'qib bo'lmasa ``ValidationError`` — bu holda job yaratilmaydi.
    """
    fmt = validate_upload(uploaded)
    importer = CourseQuestionImporter(fmt, course, user)
    try:
        report = importer.run(uploaded, dry_run=True)
    except EdumindIOError as exc:
        raise ValidationError(str(exc)) from exc

    result = report.result
    new_topics = sorted(
        {q.topic.strip() for q in result.questions if importer.topics.is_new(q.topic)}
    )
    uploaded.seek(0)
    return ImportJob.objects.create(
        course=course,
        created_by=user,
        file=uploaded,
        original_name=Path(uploaded.name).name[:255],
        format=fmt,
        total_rows=result.total_rows,
        valid_rows=len(result.entries),
        error_rows=_errors_to_json(result),
        new_topics=new_topics,
    )


def preview_import_job(job: ImportJob) -> ImportPreview:
    importer = CourseQuestionImporter(job.format, job.course, job.created_by)
    with job.file.open("rb") as fh:
        report = importer.run(fh, dry_run=True)
    return ImportPreview(job=job, result=report.result)


def confirm_import_job(job: ImportJob, user) -> int:
    """To'g'ri qatorlarni saqlaydi (xato qatorlar ko'rib chiqish sahifasida ko'rsatilgan)."""
    if not job.is_pending:
        raise ValidationError("Bu import allaqachon yakunlangan.")
    importer = CourseQuestionImporter(job.format, job.course, user, allow_partial=True)
    with transaction.atomic():
        with job.file.open("rb") as fh:
            report = importer.run(fh)
        job.status = ImportJob.Status.DONE
        job.imported_count = report.saved
        job.save(update_fields=["status", "imported_count", "updated_at"])
    return report.saved


def cancel_import_job(job: ImportJob) -> None:
    if job.is_pending:
        job.status = ImportJob.Status.CANCELLED
        job.save(update_fields=["status", "updated_at"])


# ---------- Eksport ----------


@dataclass(frozen=True)
class QuestionExport(ExportFile):
    """Savollar fayli: nechta savol yozilgani va format qo'llamagani uchun tashlab ketilgani."""

    written: int
    skipped: int


def export_questions(questions: QuerySet[Question], fmt: str, basename: str) -> QuestionExport:
    """Savollarni faylga yozadi. Format qo'llamaydigan savollar ``skipped`` da hisoblanadi."""
    if fmt not in EXPORT_FORMATS:
        raise ValidationError(f"Noma'lum eksport formati: {fmt}")
    dtos = [question_to_dto(q) for q in questions.with_choices().prefetch_related("topic")]
    buffer = io.BytesIO()
    written = get_format(fmt).write(dtos, buffer)
    return QuestionExport(
        content=buffer.getvalue(),
        filename=f"{basename}.{EXPORT_EXTENSIONS[fmt]}",
        content_type=CONTENT_TYPES[fmt],
        written=written,
        skipped=len(dtos) - written,
    )


SAMPLE_QUESTIONS = [
    QuestionDTO(
        text="O'zbekiston poytaxti qaysi shahar?",
        choices=[ChoiceDTO("Samarqand"), ChoiceDTO("Toshkent", True), ChoiceDTO("Buxoro")],
        topic="Geografiya",
        difficulty=Difficulty.EASY,
    ),
    QuestionDTO(
        text="Qaysilari juft son?",
        type=QuestionType.MULTIPLE,
        choices=[ChoiceDTO("2", True), ChoiceDTO("3"), ChoiceDTO("4", True)],
        topic="Matematika",
        points=2,
        explanation="Juft son 2 ga qoldiqsiz bo'linadi",
    ),
    QuestionDTO(
        text="Yer Quyosh atrofida aylanadi",
        type=QuestionType.TRUE_FALSE,
        choices=[ChoiceDTO("To'g'ri", True), ChoiceDTO("Noto'g'ri")],
        topic="Astronomiya",
    ),
    QuestionDTO(
        text="2 + 2 * 2 = ?",
        type=QuestionType.SHORT,
        answers=["6", "olti"],
        topic="Matematika",
        difficulty=Difficulty.HARD,
    ),
]


def sample_file(fmt: str) -> QuestionExport:
    """Import uchun namuna fayl (har bir savol turidan bittadan)."""
    if fmt not in IMPORT_FORMATS:
        raise ValidationError(f"Noma'lum format: {fmt}")
    buffer = io.BytesIO()
    written = get_format(fmt).write(SAMPLE_QUESTIONS, buffer)
    return QuestionExport(
        content=buffer.getvalue(),
        filename=f"savollar_namuna.{EXPORT_EXTENSIONS[fmt]}",
        content_type=CONTENT_TYPES[fmt],
        written=written,
        skipped=len(SAMPLE_QUESTIONS) - written,
    )
