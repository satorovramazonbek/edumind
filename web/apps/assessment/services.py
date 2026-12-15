"""Test topshirish servislari (Facade): view'lar faqat shu funksiyalarni chaqiradi.

Urinish hayoti::

    start_attempt() -> save_answers() ... -> submit_attempt()
                                         +-> vaqt tugasa: finalize_expired()

Savollar va variantlar tartibi urinish boshlanganda ``quizkit.services.create_attempt``
tomonidan "muzlatiladi", baholash esa ``quizkit.services.grade_attempt`` (testning
baholash strategiyasi) orqali bajariladi. Bu modul faqat EduMind qoidalarini qo'shadi:
urinishlar soni, muddatlar, avtomatik topshirish va o'qituvchining qo'lda bahosi.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from quizkit.conf import quizkit_settings
from quizkit.models import Answer, Attempt, Choice, Question, QuestionType, Quiz
from quizkit.selectors import InsufficientQuestionsError
from quizkit.services import create_attempt, grade_attempt

TEXT_ANSWER_MAX_LENGTH = Answer._meta.get_field("text_answer").max_length
SINGLE_CHOICE_TYPES = (QuestionType.SINGLE, QuestionType.TRUE_FALSE)


class AssessmentError(Exception):
    """Foydalanuvchiga ko'rsatiladigan xato (sababi o'zbek tilida)."""


class InvalidAnswerError(AssessmentError):
    """Javob savolga mos emas (begona savol/variant yoki noto'g'ri javob turi)."""


class AttemptClosedError(AssessmentError):
    """Urinish topshirilgan yoki vaqti tugagan — javob qabul qilinmaydi."""

    def __init__(self, attempt: Attempt, message: str = "Urinish yakunlangan."):
        self.attempt = attempt
        super().__init__(message)


# ---------------------------------------------------------------- Muddatlar


def attempt_deadline(attempt: Attempt) -> datetime | None:
    """Urinish tugashi kerak bo'lgan vaqt: vaqt cheklovi va test tugash sanasidan eng ertasi."""
    quiz = attempt.quiz
    candidates = []
    if quiz.time_limit_min:
        candidates.append(attempt.started_at + timedelta(minutes=quiz.time_limit_min))
    if quiz.closes_at:
        candidates.append(quiz.closes_at)
    return min(candidates) if candidates else None


def remaining_seconds(attempt: Attempt, now: datetime | None = None) -> int | None:
    deadline = attempt_deadline(attempt)
    if deadline is None:
        return None
    return max(0, int((deadline - (now or timezone.now())).total_seconds()))


def is_expired(attempt: Attempt, now: datetime | None = None) -> bool:
    """Vaqt tugaganmi. Tarmoq kechikishi uchun ``QUIZKIT["GRACE_PERIOD_SECONDS"]`` imtiyoz."""
    deadline = attempt_deadline(attempt)
    if deadline is None:
        return False
    grace = timedelta(seconds=quizkit_settings.GRACE_PERIOD_SECONDS)
    return (now or timezone.now()) > deadline + grace


def finalize_expired(attempt: Attempt, now: datetime | None = None) -> bool:
    """Vaqti tugagan urinishni saqlangan javoblar bilan avtomatik topshiradi.

    Yakunlangan bo'lsa ``True``. Tugash vaqti sifatida muddat (deadline) yoziladi.
    """
    if attempt.status != Attempt.Status.IN_PROGRESS or not is_expired(attempt, now):
        return False
    attempt.finished_at = attempt_deadline(attempt)
    grade_attempt(attempt, status=Attempt.Status.EXPIRED)
    return True


def close_expired_attempts(now: datetime | None = None) -> int:
    """Barcha vaqti o'tgan urinishlarni yakunlaydi (management buyrug'i uchun)."""
    now = now or timezone.now()
    candidates = Attempt.objects.filter(
        Q(quiz__time_limit_min__isnull=False) | Q(quiz__closes_at__isnull=False),
        status=Attempt.Status.IN_PROGRESS,
    ).select_related("quiz")
    closed = 0
    for attempt in candidates:
        with transaction.atomic():
            locked = _lock(attempt)
            if finalize_expired(locked, now):
                closed += 1
    return closed


# ---------------------------------------------------------------- Boshlash


def user_attempts(quiz: Quiz, user):
    return Attempt.objects.filter(quiz=quiz, user=user)


def active_attempt(quiz: Quiz, user, now: datetime | None = None) -> Attempt | None:
    """Davom etayotgan urinish. Vaqti o'tgan bo'lsa — avval avtomatik topshiriladi."""
    attempt = (
        user_attempts(quiz, user)
        .filter(status=Attempt.Status.IN_PROGRESS)
        .select_related("quiz")
        .first()
    )
    if attempt and finalize_expired(attempt, now):
        return None
    return attempt


def attempts_left(quiz: Quiz, user) -> int | None:
    """Qolgan urinishlar soni; ``None`` — cheklanmagan."""
    if not quiz.max_attempts:
        return None
    return max(0, quiz.max_attempts - user_attempts(quiz, user).count())


def start_block_reason(quiz: Quiz, user, now: datetime | None = None) -> str | None:
    """Yangi urinish boshlab bo'lmasa — sababi, aks holda ``None``."""
    now = now or timezone.now()
    if not quiz.is_published:
        return "Test hali e'lon qilinmagan."
    if quiz.opens_at and now < quiz.opens_at:
        return f"Test {timezone.localtime(quiz.opens_at):%d.%m.%Y %H:%M} da ochiladi."
    if quiz.closes_at and now >= quiz.closes_at:
        return "Test yopilgan."
    if attempts_left(quiz, user) == 0:
        return "Urinishlar soni tugagan."
    return None


@transaction.atomic
def start_attempt(quiz: Quiz, user, now: datetime | None = None) -> Attempt:
    """Testni boshlaydi yoki davom etayotgan urinishni qaytaradi."""
    # Ikki marta bosilganda ikkita urinish yaratilmasligi uchun test qatori qulflanadi
    quiz = Quiz.objects.select_for_update().get(pk=quiz.pk)
    existing = active_attempt(quiz, user, now)
    if existing:
        return existing
    reason = start_block_reason(quiz, user, now)
    if reason:
        raise AssessmentError(reason)
    try:
        attempt = create_attempt(quiz, user)
    except InsufficientQuestionsError as exc:
        raise AssessmentError(
            "Testni tuzib bo'lmadi: savollar bankida savol yetarli emas. "
            "O'qituvchiga murojaat qiling."
        ) from exc
    if not attempt.question_order:
        raise AssessmentError("Testda savol yo'q.")
    if now is not None:
        attempt.started_at = now
        attempt.save(update_fields=["started_at"])
    return attempt


# ---------------------------------------------------------------- Savollar va javoblar


@dataclass
class AttemptItem:
    """Urinishdagi bitta savol (muzlatilgan tartibda)."""

    number: int
    question: Question
    choices: list[Choice]
    answer: Answer | None = None

    @property
    def field_name(self) -> str:
        return f"q-{self.question.pk}"

    @property
    def selected_ids(self) -> set[int]:
        return {c.pk for c in self.answer.selected_choices.all()} if self.answer else set()

    @property
    def text_answer(self) -> str:
        return self.answer.text_answer if self.answer else ""

    @property
    def is_answered(self) -> bool:
        return bool(self.selected_ids or self.text_answer.strip())


def attempt_items(attempt: Attempt) -> list[AttemptItem]:
    """Urinish savollari muzlatilgan tartibda, saqlangan javoblari bilan.

    O'chirilgan savol va variantlar tashlab ketiladi. So'rovlar soni savollar soniga bog'liq emas.
    """
    by_id = Question.objects.prefetch_related("choices").in_bulk(attempt.question_order)
    answers = {a.question_id: a for a in attempt.answers.prefetch_related("selected_choices")}
    items: list[AttemptItem] = []
    for qid in attempt.question_order:
        question = by_id.get(qid)
        if question is None:
            continue
        choices = {c.pk: c for c in question.choices.all()}
        order = attempt.choice_order.get(str(qid), list(choices))
        ordered = [choices[pk] for pk in order if pk in choices]
        items.append(AttemptItem(len(items) + 1, question, ordered, answers.get(qid)))
    return items


@dataclass(frozen=True)
class SubmittedAnswer:
    choice_ids: list[int] = field(default_factory=list)
    text: str = ""

    @property
    def is_empty(self) -> bool:
        return not self.choice_ids and not self.text


def parse_answers(data, items: list[AttemptItem]) -> dict[int, SubmittedAnswer]:
    """Forma ma'lumotidan (``q-<savol_id>`` maydonlari) javoblarni ajratadi.

    Begona savol va variant ID'lari, bir javobli savoldagi ortiqcha belgilar e'tiborsiz qoldiriladi.
    """
    result: dict[int, SubmittedAnswer] = {}
    for item in items:
        question = item.question
        if question.is_short:
            text = (data.get(item.field_name) or "").strip()[:TEXT_ANSWER_MAX_LENGTH]
            result[question.pk] = SubmittedAnswer(text=text)
            continue
        allowed = {c.pk for c in item.choices}
        ids: list[int] = []
        for raw in data.getlist(item.field_name):
            if str(raw).isdigit() and int(raw) in allowed and int(raw) not in ids:
                ids.append(int(raw))
        if question.type in SINGLE_CHOICE_TYPES:
            ids = ids[:1]
        result[question.pk] = SubmittedAnswer(choice_ids=ids)
    return result


def _lock(attempt: Attempt) -> Attempt:
    return Attempt.objects.select_for_update().select_related("quiz").get(pk=attempt.pk)


def _closed_reason(attempt: Attempt, now: datetime | None) -> str | None:
    """Javob qabul qilib bo'lmasa — sababi. Vaqti tugagan urinish shu yerda yakunlanadi.

    Xato tranzaksiyadan *tashqarida* ko'tariladi, aks holda avtomatik topshirish ham
    bekor (rollback) bo'lib ketadi.
    """
    if attempt.status != Attempt.Status.IN_PROGRESS:
        return "Urinish yakunlangan."
    if finalize_expired(attempt, now):
        return "Vaqt tugadi, test avtomatik topshirildi."
    return None


def _store_answers(
    attempt: Attempt, items: list[AttemptItem], answers: dict[int, SubmittedAnswer]
) -> int:
    existing = {item.question.pk: item.answer for item in items if item.answer}
    changed = 0
    for qid, submitted in answers.items():
        answer = existing.get(qid)
        if answer is None:
            if submitted.is_empty:
                continue
            answer = Answer.objects.create(attempt=attempt, question_id=qid)
        elif answer.text_answer == submitted.text and {
            c.pk for c in answer.selected_choices.all()
        } == set(submitted.choice_ids):
            continue
        answer.text_answer = submitted.text
        answer.save(update_fields=["text_answer"])
        answer.selected_choices.set(submitted.choice_ids)
        changed += 1
    return changed


def save_answers(attempt: Attempt, data, now: datetime | None = None) -> int:
    """Javoblarni saqlaydi (forma to'liq yuboriladi). O'zgargan javoblar sonini qaytaradi.

    Urinish yopilgan yoki vaqt tugagan bo'lsa ``AttemptClosedError``.
    """
    with transaction.atomic():
        attempt = _lock(attempt)
        reason = _closed_reason(attempt, now)
        if reason is None:
            items = attempt_items(attempt)
            return _store_answers(attempt, items, parse_answers(data, items))
    raise AttemptClosedError(attempt, reason)


def _check_answer(item: AttemptItem | None, submitted: SubmittedAnswer) -> None:
    if item is None:
        raise InvalidAnswerError("Savol bu urinishga tegishli emas.")
    question = item.question
    prefix = f"{item.number}-savol: "
    if question.is_short:
        if submitted.choice_ids:
            raise InvalidAnswerError(prefix + "qisqa javobli savolda variant tanlanmaydi.")
        return
    if submitted.text:
        raise InvalidAnswerError(prefix + "bu savolga matnli javob berilmaydi.")
    if not set(submitted.choice_ids) <= {c.pk for c in item.choices}:
        raise InvalidAnswerError(prefix + "variant bu savolga tegishli emas.")
    if question.type in SINGLE_CHOICE_TYPES and len(set(submitted.choice_ids)) > 1:
        raise InvalidAnswerError(prefix + "faqat bitta variant tanlash mumkin.")


def update_answers(
    attempt: Attempt, answers: dict[int, SubmittedAnswer], now: datetime | None = None
) -> int:
    """Faqat berilgan savollar javobini yangilaydi (REST API uchun), qolganlari o'zgarmaydi.

    Formadan farqli ravishda noto'g'ri ID'lar jim tashlab ketilmaydi: bitta javob xato bo'lsa
    ``InvalidAnswerError`` ko'tariladi va hech narsa saqlanmaydi.
    """
    with transaction.atomic():
        attempt = _lock(attempt)
        reason = _closed_reason(attempt, now)
        if reason is None:
            items = attempt_items(attempt)
            by_id = {item.question.pk: item for item in items}
            for qid, submitted in answers.items():
                _check_answer(by_id.get(qid), submitted)
            return _store_answers(attempt, items, answers)
    raise AttemptClosedError(attempt, reason)


def submit_attempt(attempt: Attempt, data=None, now: datetime | None = None) -> Attempt:
    """Oxirgi javoblarni saqlab, urinishni baholaydi.

    Muddatdan keyin (imtiyoz vaqti ichida) kelgan topshirish "vaqt tugagan" deb belgilanadi.
    """
    with transaction.atomic():
        attempt = _lock(attempt)
        reason = _closed_reason(attempt, now)
        if reason is None:
            if data is not None:
                items = attempt_items(attempt)
                _store_answers(attempt, items, parse_answers(data, items))
            now = now or timezone.now()
            deadline = attempt_deadline(attempt)
            if deadline and now >= deadline:
                attempt.finished_at = deadline
                status = Attempt.Status.EXPIRED
            else:
                attempt.finished_at = now
                status = Attempt.Status.SUBMITTED
            return grade_attempt(attempt, status=status)
    raise AttemptClosedError(attempt, reason)


# ---------------------------------------------------------------- O'qituvchi bahosi


def parse_score(raw) -> Decimal | None:
    """Formadagi ballni o'qiydi: bo'sh — ``None`` (qo'lda bahoni bekor qilish)."""
    raw = str(raw or "").strip().replace(",", ".")
    if not raw:
        return None
    try:
        return Decimal(raw)
    except InvalidOperation as exc:
        raise AssessmentError("Ball son bo'lishi kerak.") from exc


def recalculate_score(attempt: Attempt) -> Attempt:
    """Javob ballari (qo'lda qo'yilganlari ustun) yig'indisidan umumiy ballni qayta hisoblaydi."""
    total = sum((a.final_score or Decimal(0) for a in attempt.answers.all()), Decimal(0))
    attempt.score = max(total, Decimal(0))
    attempt.save(update_fields=["score"])
    return attempt


@transaction.atomic
def set_manual_score(answer: Answer, value: Decimal | None) -> Answer:
    """O'qituvchi qisqa javobli savolga ballni qo'lda qo'yadi.

    ``None`` — qo'lda bahoni bekor qilib, avtomatik ballga qaytish.
    """
    attempt = _lock(answer.attempt)
    if attempt.status == Attempt.Status.IN_PROGRESS:
        raise AssessmentError("Urinish hali yakunlanmagan.")
    if not answer.question.is_short:
        raise AssessmentError("Ballni faqat qisqa javobli savollarda qo'lda o'zgartirish mumkin.")
    points = Decimal(answer.question.points)
    if value is not None:
        value = value.quantize(Decimal("0.01"))
        if not Decimal(0) <= value <= points:
            raise AssessmentError(f"Ball 0 dan {points.normalize()} gacha bo'lishi kerak.")
    answer.manual_override = value
    answer.save(update_fields=["manual_override"])
    recalculate_score(attempt)
    return answer


# ---------------------------------------------------------------- Natija


class ResultStatus:
    CORRECT = "correct"
    PARTIAL = "partial"
    WRONG = "wrong"
    UNANSWERED = "unanswered"


@dataclass
class ResultRow:
    item: AttemptItem
    score: Decimal
    status: str

    @property
    def question(self) -> Question:
        return self.item.question

    @property
    def points(self) -> Decimal:
        return Decimal(self.item.question.points)

    @property
    def overridden(self) -> bool:
        return bool(self.item.answer and self.item.answer.manual_override is not None)


@dataclass
class AttemptResult:
    attempt: Attempt
    rows: list[ResultRow]

    def count(self, status: str) -> int:
        return sum(1 for r in self.rows if r.status == status)

    @property
    def correct_count(self) -> int:
        return self.count(ResultStatus.CORRECT)

    @property
    def wrong_count(self) -> int:
        return self.count(ResultStatus.WRONG) + self.count(ResultStatus.PARTIAL)

    @property
    def unanswered_count(self) -> int:
        return self.count(ResultStatus.UNANSWERED)

    @property
    def percent(self) -> int:
        if not self.attempt.max_score:
            return 0
        return round(100 * (self.attempt.score or 0) / self.attempt.max_score)


def build_result(attempt: Attempt) -> AttemptResult:
    rows = []
    for item in attempt_items(attempt):
        score = (item.answer.final_score if item.answer else None) or Decimal(0)
        points = Decimal(item.question.points)
        if not item.is_answered and not (item.answer and item.answer.manual_override):
            status = ResultStatus.UNANSWERED
        elif score >= points:
            status = ResultStatus.CORRECT
        elif score > 0:
            status = ResultStatus.PARTIAL
        else:
            status = ResultStatus.WRONG
        rows.append(ResultRow(item, score, status))
    return AttemptResult(attempt, rows)
