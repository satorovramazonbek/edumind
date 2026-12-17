"""O'qituvchi hisobotlari (Facade): test statistikasi va natijalarni eksport qilish.

* :func:`quiz_report` — bitta test: o'rtacha ball, eng ko'p xato qilingan savollar,
  topshirmagan talabalar;
* :func:`course_report` — kursdagi barcha testlar qisqacha;
* :func:`student_topic_report` — talabaning mavzular kesimidagi natijalari (grafik uchun);
* :func:`export_quiz_report` — natijalar yoki savollar statistikasini XLSX/CSV ga
  (``edumind_io.write_table`` orqali) yozadi.

Talaba bahosi sifatida uning **eng yaxshi** yakunlangan urinishi olinadi; savollar
statistikasi esa barcha yakunlangan urinishlar bo'yicha hisoblanadi.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.text import slugify

from apps.assessment.services import finalize_expired
from apps.core.export import ExportFile
from apps.core.utils import percent
from apps.courses.models import Course, Topic
from edumind_io import Table, get_table_writer, write_table
from quizkit.models import Attempt, Question, Quiz

FINISHED = (Attempt.Status.SUBMITTED, Attempt.Status.EXPIRED)
EXPORT_FORMATS = ("xlsx", "csv")
EXPORT_KINDS = ("results", "questions")


def _avg(values: list[Decimal]) -> Decimal | None:
    if not values:
        return None
    return (sum(values, Decimal(0)) / len(values)).quantize(Decimal("0.01"), ROUND_HALF_UP)


# ---------------------------------------------------------------- Ma'lumot tuzilmalari


class StudentStatus:
    SUBMITTED = "submitted"
    IN_PROGRESS = "in_progress"
    NOT_STARTED = "not_started"

    LABELS = {
        SUBMITTED: "Topshirgan",
        IN_PROGRESS: "Yechmoqda",
        NOT_STARTED: "Topshirmagan",
    }


@dataclass
class StudentRow:
    student: object
    best: Attempt | None = None
    attempts: int = 0
    in_progress: bool = False

    @property
    def status(self) -> str:
        if self.best is not None:
            return StudentStatus.SUBMITTED
        return StudentStatus.IN_PROGRESS if self.in_progress else StudentStatus.NOT_STARTED

    @property
    def status_label(self) -> str:
        return StudentStatus.LABELS[self.status]

    @property
    def percent(self) -> int | None:
        return percent(self.best.score, self.best.max_score) if self.best else None


@dataclass
class QuestionStat:
    question: Question
    asked: int = 0
    correct: int = 0
    unanswered: int = 0

    @property
    def wrong(self) -> int:
        """Noto'g'ri, qisman to'g'ri yoki javobsiz qolgan holatlar."""
        return self.asked - self.correct

    @property
    def error_rate(self) -> int:
        return percent(self.wrong, self.asked) or 0


@dataclass
class QuizReport:
    quiz: Quiz
    students: list[StudentRow]
    questions: list[QuestionStat] = field(default_factory=list)
    finished_attempts: int = 0

    @property
    def submitted(self) -> list[StudentRow]:
        return [r for r in self.students if r.best is not None]

    @property
    def not_submitted(self) -> list[StudentRow]:
        return [r for r in self.students if r.best is None]

    @property
    def average_score(self) -> Decimal | None:
        return _avg([Decimal(r.best.score or 0) for r in self.submitted])

    @property
    def average_percent(self) -> int | None:
        # Yaxlitlangan foizlardan emas, aniq nisbatlardan
        ratios = [
            Decimal(r.best.score or 0) / Decimal(r.best.max_score)
            for r in self.submitted
            if r.best.max_score
        ]
        if not ratios:
            return None
        return percent(sum(ratios, Decimal(0)), len(ratios))

    @property
    def average_max_score(self) -> Decimal | None:
        return _avg([Decimal(r.best.max_score) for r in self.submitted])

    @property
    def hardest(self) -> list[QuestionStat]:
        """Eng ko'p xato qilingan savollar (kamida bitta xato bo'lganlari)."""
        return [s for s in self.questions if s.wrong][:10]


# ---------------------------------------------------------------- Hisoblash


def _finalize_overdue(quiz: Quiz) -> None:
    """Vaqti o'tib, hali yakunlanmagan urinishlar hisobotdan oldin topshiriladi."""
    for attempt in quiz.attempts.filter(status=Attempt.Status.IN_PROGRESS).select_related("quiz"):
        finalize_expired(attempt)


def _is_answered(answer) -> bool:
    return bool(answer.text_answer.strip() or answer.selected_choices.all())


def _question_stats(attempts: list[Attempt]) -> list[QuestionStat]:
    ids = {qid for a in attempts for qid in a.question_order}
    by_id = Question.objects.in_bulk(ids)
    stats: dict[int, QuestionStat] = {}
    for attempt in attempts:
        answers = {a.question_id: a for a in attempt.answers.all()}
        for qid in attempt.question_order:
            question = by_id.get(qid)
            if question is None:
                continue
            stat = stats.setdefault(qid, QuestionStat(question))
            stat.asked += 1
            answer = answers.get(qid)
            if answer is None or (not _is_answered(answer) and answer.manual_override is None):
                stat.unanswered += 1
                continue
            final = answer.final_score
            if final is not None and final >= question.points:
                stat.correct += 1
    return sorted(stats.values(), key=lambda s: (-s.error_rate, -s.wrong, s.question.pk))


def quiz_report(quiz: Quiz, course: Course) -> QuizReport:
    _finalize_overdue(quiz)
    students = list(course.students.order_by("full_name", "email"))
    student_ids = {s.pk for s in students}
    attempts = list(
        quiz.attempts.filter(user_id__in=student_ids)
        .prefetch_related("answers__selected_choices")
        .order_by("started_at")
    )
    rows = {s.pk: StudentRow(s) for s in students}
    finished = []
    for attempt in attempts:
        row = rows[attempt.user_id]
        row.attempts += 1
        if attempt.status == Attempt.Status.IN_PROGRESS:
            row.in_progress = True
            continue
        finished.append(attempt)
        # Eng yuqori ball; teng bo'lsa — birinchisi
        if row.best is None or (attempt.score or 0) > (row.best.score or 0):
            row.best = attempt
    return QuizReport(
        quiz=quiz,
        students=list(rows.values()),
        questions=_question_stats(finished),
        finished_attempts=len(finished),
    )


@dataclass
class CourseQuizSummary:
    quiz: Quiz
    report: QuizReport

    @property
    def submitted_count(self) -> int:
        return len(self.report.submitted)

    @property
    def student_count(self) -> int:
        return len(self.report.students)


def course_report(course: Course) -> list[CourseQuizSummary]:
    quizzes = Quiz.objects.for_context(course).order_by("-created_at")
    return [CourseQuizSummary(q, quiz_report(q, course)) for q in quizzes]


# ---------------------------------------------------------------- Talaba: mavzular kesimi


@dataclass
class TopicStat:
    """Bitta mavzu bo'yicha talaba to'plagan va to'plash mumkin bo'lgan ballar."""

    topic: Topic | None
    earned: Decimal = Decimal(0)
    possible: Decimal = Decimal(0)
    questions: int = 0
    correct: int = 0

    @property
    def title(self) -> str:
        return self.topic.title if self.topic else "Mavzusiz savollar"

    @property
    def percent(self) -> int | None:
        if not self.questions:
            return None
        # Manfiy ball (jarimali baholash) grafikda 0% dan pastga tushmaydi
        return max(percent(self.earned, self.possible) or 0, 0)

    @property
    def level(self) -> str:
        """Grafik rangi uchun: ``good`` (80%+), ``fair`` (50–79%), ``weak``."""
        value = self.percent
        if value is None:
            return "none"
        if value >= 80:
            return "good"
        return "fair" if value >= 50 else "weak"


@dataclass
class StudentTopicReport:
    course: Course
    student: object
    topics: list[TopicStat]
    quizzes: int = 0

    @property
    def with_data(self) -> list[TopicStat]:
        return [t for t in self.topics if t.questions]

    @property
    def total(self) -> TopicStat:
        """Umumiy natija: barcha mavzular ballari yig'indisi (foizlar o'rtachasi emas)."""
        total = TopicStat(None)
        for t in self.topics:
            total.questions += t.questions
            total.correct += t.correct
            total.earned += t.earned
            total.possible += t.possible
        return total

    @property
    def weakest(self) -> TopicStat | None:
        """Eng past natijali mavzu (kamida ikki mavzuda natija bo'lsa)."""
        rated = self.with_data
        if len(rated) < 2:
            return None
        return min(rated, key=lambda t: (t.percent, -t.questions))


def _best_attempts(course: Course, student) -> list[Attempt]:
    """Kursdagi har bir test bo'yicha talabaning eng yaxshi yakunlangan urinishi."""
    quizzes = Quiz.objects.for_context(course)
    attempts = Attempt.objects.filter(quiz__in=quizzes, user=student)
    for attempt in attempts.filter(status=Attempt.Status.IN_PROGRESS).select_related("quiz"):
        finalize_expired(attempt)
    best: dict[int, Attempt] = {}
    finished = (
        attempts.filter(status__in=FINISHED).prefetch_related("answers").order_by("started_at")
    )
    for attempt in finished:
        current = best.get(attempt.quiz_id)
        # quiz_report bilan bir xil: eng yuqori ball, teng bo'lsa — birinchisi
        if current is None or (attempt.score or 0) > (current.score or 0):
            best[attempt.quiz_id] = attempt
    return list(best.values())


def student_topic_report(course: Course, student) -> StudentTopicReport:
    """Talabaning kurs mavzulari kesimidagi natijalari.

    Har bir test bo'yicha eng yaxshi urinish olinadi (o'qituvchi hisobotidagidek),
    savollar mavzusi bo'yicha ballar yig'iladi. Kursning barcha mavzulari ro'yxatda
    bo'ladi — natijasi yo'qlari ham, "Mavzusiz savollar" esa faqat bor bo'lsa, oxirida.
    """
    attempts = _best_attempts(course, student)
    topics = list(course.topics.all())
    stats: dict[int | None, TopicStat] = {t.pk: TopicStat(t) for t in topics}
    topic_ct = ContentType.objects.get_for_model(Topic)

    question_ids = {qid for a in attempts for qid in a.question_order}
    by_id = Question.objects.in_bulk(question_ids)
    for attempt in attempts:
        answers = {a.question_id: a for a in attempt.answers.all()}
        for qid in attempt.question_order:
            question = by_id.get(qid)
            if question is None:
                continue
            key = question.topic_id if question.topic_ct_id == topic_ct.pk else None
            stat = stats.get(key)
            if stat is None:
                # Boshqa kursning mavzusi yoki o'chirilgan mavzu — "mavzusiz" deb olinadi
                stat = stats.setdefault(None, TopicStat(None))
            answer = answers.get(qid)
            score = (answer.final_score if answer else None) or Decimal(0)
            stat.questions += 1
            stat.possible += question.points
            stat.earned += score
            if score >= question.points:
                stat.correct += 1

    ordered = [stats[t.pk] for t in topics]
    if None in stats:
        ordered.append(stats[None])
    return StudentTopicReport(course, student, ordered, quizzes=len(attempts))


# ---------------------------------------------------------------- Eksport


def results_table(report: QuizReport) -> Table:
    headers = [
        "Talaba",
        "Email",
        "Holat",
        "Urinishlar",
        "Ball",
        "Maksimal ball",
        "Foiz",
        "Topshirilgan vaqt",
    ]
    rows = []
    for row in report.students:
        best = row.best
        rows.append(
            [
                row.student.get_full_name() or row.student.email,
                row.student.email,
                row.status_label,
                row.attempts,
                best.score if best else None,
                best.max_score if best else None,
                row.percent,
                timezone.localtime(best.finished_at) if best and best.finished_at else None,
            ]
        )
    return Table("Natijalar", headers, rows)


def questions_table(report: QuizReport) -> Table:
    headers = ["Savol", "Turi", "Berilgan", "To'g'ri", "Xato", "Javobsiz", "Xato foizi"]
    rows = [
        [
            " ".join(s.question.text.split()),
            s.question.get_type_display(),
            s.asked,
            s.correct,
            s.wrong,
            s.unanswered,
            s.error_rate,
        ]
        for s in report.questions
    ]
    return Table("Savollar", headers, rows)


def export_quiz_report(report: QuizReport, fmt: str, kind: str = "results") -> ExportFile:
    if fmt not in EXPORT_FORMATS:
        raise ValidationError(f"Noma'lum eksport formati: {fmt}")
    if kind not in EXPORT_KINDS:
        raise ValidationError(f"Noma'lum hisobot turi: {kind}")
    table = results_table(report) if kind == "results" else questions_table(report)
    buffer = io.BytesIO()
    write_table(table, buffer, fmt=fmt)
    writer = get_table_writer(fmt)
    base = slugify(report.quiz.title) or f"test-{report.quiz.pk}"
    suffix = "natijalar" if kind == "results" else "savollar"
    return ExportFile(
        content=buffer.getvalue(),
        filename=f"{base}-{suffix}.{writer.extension}",
        content_type=writer.content_type,
    )
