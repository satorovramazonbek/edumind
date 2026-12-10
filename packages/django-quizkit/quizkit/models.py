"""quizkit modellari: savollar banki (``Question``, ``Choice``), testlar (``Quiz``,
``QuizQuestion``, ``QuizRule``) va urinishlar (``Attempt``, ``Answer``).

Paket loyihaning modellariga to'g'ridan-to'g'ri bog'lanmaydi:

* egasi — ``settings.AUTH_USER_MODEL``;
* kontekst (masalan, kurs) — ``GenericForeignKey`` (``context``);
* mavzu — ``GenericForeignKey`` (``topic``), ruxsat etilgan model ``QUIZKIT["TOPIC_MODEL"]``
  sozlamasida beriladi (masalan, ``"courses.Topic"``). Sozlama ``None`` bo'lsa, mavzusiz ishlaydi.

Qisqa javobli savolda qabul qilinadigan javoblar ``is_correct=True`` bo'lgan ``Choice`` lar
sifatida saqlanadi (talabaga ko'rsatilmaydi).
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from quizkit.conf import get_topic_model
from quizkit.scoring import scoring_choices
from quizkit.utils import normalize_answer


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("yaratilgan", auto_now_add=True)
    updated_at = models.DateTimeField("o'zgartirilgan", auto_now=True)

    class Meta:
        abstract = True


class QuestionType(models.TextChoices):
    SINGLE = "single", "Bir javobli"
    MULTIPLE = "multiple", "Ko'p javobli"
    TRUE_FALSE = "true_false", "To'g'ri / noto'g'ri"
    SHORT = "short", "Qisqa javob"


class Difficulty(models.TextChoices):
    EASY = "easy", "Oson"
    MEDIUM = "medium", "O'rta"
    HARD = "hard", "Qiyin"


def _content_type_for(obj) -> ContentType | None:
    return None if obj is None else ContentType.objects.get_for_model(obj)


class QuestionQuerySet(models.QuerySet):
    def for_context(self, obj):
        """Berilgan kontekstga (masalan, kursga) tegishli savollar."""
        return self.filter(context_ct=_content_type_for(obj), context_id=obj.pk)

    def for_topic(self, topic):
        """Mavzu bo'yicha; ``None`` — mavzusiz savollar."""
        if topic is None:
            return self.filter(topic_id__isnull=True)
        return self.filter(topic_ct=_content_type_for(topic), topic_id=topic.pk)

    def for_topics(self, topics: Iterable):
        topics = list(topics)
        if not topics:
            return self.none()
        return self.filter(
            topic_ct=_content_type_for(topics[0]), topic_id__in=[t.pk for t in topics]
        )

    def search(self, text: str):
        text = (text or "").strip()
        return self.filter(text__icontains=text) if text else self

    def with_choices(self):
        """Ro'yxat sahifalari uchun: N+1 so'rovsiz variantlar va egasi."""
        return self.select_related("owner").prefetch_related("choices")


class Question(TimeStampedModel):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="quizkit_questions",
        verbose_name="egasi",
    )

    context_ct = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        related_name="+",
        null=True,
        blank=True,
        verbose_name="kontekst turi",
    )
    context_id = models.PositiveBigIntegerField("kontekst ID", null=True, blank=True)
    context = GenericForeignKey("context_ct", "context_id")

    topic_ct = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        related_name="+",
        null=True,
        blank=True,
        verbose_name="mavzu turi",
    )
    topic_id = models.PositiveBigIntegerField("mavzu ID", null=True, blank=True)
    topic = GenericForeignKey("topic_ct", "topic_id")

    type = models.CharField(
        "turi", max_length=16, choices=QuestionType.choices, default=QuestionType.SINGLE
    )
    text = models.TextField("savol matni")
    difficulty = models.CharField(
        "qiyinlik", max_length=8, choices=Difficulty.choices, default=Difficulty.MEDIUM
    )
    explanation = models.TextField("izoh", blank=True)
    points = models.DecimalField(
        "ball",
        max_digits=6,
        decimal_places=2,
        default=Decimal("1"),
        validators=[MinValueValidator(Decimal("0.01"))],
    )

    objects = QuestionQuerySet.as_manager()

    class Meta:
        verbose_name = "savol"
        verbose_name_plural = "savollar"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["context_ct", "context_id"], name="quizkit_q_context_idx"),
            models.Index(
                fields=["topic_ct", "topic_id", "difficulty"], name="quizkit_q_topic_diff_idx"
            ),
        ]

    def __str__(self) -> str:
        text = " ".join(self.text.split())
        return text if len(text) <= 60 else f"{text[:57]}..."

    @property
    def is_short(self) -> bool:
        return self.type == QuestionType.SHORT

    @property
    def correct_choices(self) -> list[Choice]:
        # prefetch_related("choices") bo'lsa, qo'shimcha so'rov yo'q
        return [c for c in self.choices.all() if c.is_correct]

    @property
    def accepted_answers(self) -> list[str]:
        """Qisqa javobli savol uchun qabul qilinadigan javob matnlari."""
        return [c.text for c in self.correct_choices] if self.is_short else []

    def matches_text_answer(self, answer: str) -> bool:
        """Qisqa javobni tekshiradi: katta-kichik harf, ortiqcha bo'shliq va apostrof farqi yo'q."""
        given = normalize_answer(answer)
        return bool(given) and any(given == normalize_answer(a) for a in self.accepted_answers)

    def clean(self):
        super().clean()
        if self.topic_ct_id is not None:
            topic_model = get_topic_model()
            if topic_model is None:
                raise ValidationError({"topic_ct": "QUIZKIT['TOPIC_MODEL'] sozlanmagan"})
            if self.topic_ct.model_class() is not topic_model:
                raise ValidationError(
                    {"topic_ct": f"Mavzu {topic_model._meta.label} modeli bo'lishi kerak"}
                )
        if (self.topic_ct_id is None) != (self.topic_id is None):
            raise ValidationError({"topic_id": "Mavzu turi va ID birga berilishi kerak"})
        if (self.context_ct_id is None) != (self.context_id is None):
            raise ValidationError({"context_id": "Kontekst turi va ID birga berilishi kerak"})

    def choice_errors(self, choices: Iterable[Choice] | None = None) -> list[str]:
        """Variantlar savol turiga mosligini tekshiradi (forma/formset uchun).

        ``choices`` berilmasa, bazadagi variantlar tekshiriladi.
        """
        items = list(self.choices.all() if choices is None else choices)
        correct = sum(1 for c in items if c.is_correct)
        texts = [normalize_answer(c.text) for c in items]
        errors: list[str] = []

        if self.is_short:
            if not items or correct != len(items):
                errors.append("Qisqa javobli savolda kamida bitta to'g'ri javob matni kerak")
            return errors

        if len(items) < 2:
            errors.append("Kamida 2 ta javob varianti kerak")
        if any(not t for t in texts):
            errors.append("Bo'sh javob varianti bor")
        elif len(set(texts)) != len(texts):
            errors.append("Javob variantlari takrorlangan")
        if self.type == QuestionType.TRUE_FALSE and len(items) != 2:
            errors.append("To'g'ri/noto'g'ri savolda aynan 2 ta variant bo'lishi kerak")
        if self.type in (QuestionType.SINGLE, QuestionType.TRUE_FALSE) and correct != 1:
            errors.append(f"Aynan bitta to'g'ri javob bo'lishi kerak (hozir {correct} ta)")
        if self.type == QuestionType.MULTIPLE and correct < 1:
            errors.append("Kamida bitta to'g'ri javob belgilanishi kerak")
        return errors


class Choice(models.Model):
    question = models.ForeignKey(
        Question, on_delete=models.CASCADE, related_name="choices", verbose_name="savol"
    )
    text = models.TextField("matn")
    is_correct = models.BooleanField("to'g'ri javob", default=False)
    order = models.PositiveSmallIntegerField("tartib", default=0)

    class Meta:
        verbose_name = "javob varianti"
        verbose_name_plural = "javob variantlari"
        ordering = ["order", "id"]

    def __str__(self) -> str:
        return self.text


# ---------------------------------------------------------------- Testlar


class QuizQuerySet(models.QuerySet):
    def for_context(self, obj):
        """Berilgan kontekstga (masalan, kursga) tegishli testlar."""
        return self.filter(context_ct=_content_type_for(obj), context_id=obj.pk)

    def published(self):
        return self.filter(is_published=True)


class Quiz(TimeStampedModel):
    class Selection(models.TextChoices):
        MANUAL = "manual", "Savollarni qo'lda tanlash"
        RANDOM = "random", "Qoida bo'yicha tasodifiy tanlash"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="quizkit_quizzes",
        verbose_name="egasi",
    )
    context_ct = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        related_name="+",
        null=True,
        blank=True,
        verbose_name="kontekst turi",
    )
    context_id = models.PositiveBigIntegerField("kontekst ID", null=True, blank=True)
    context = GenericForeignKey("context_ct", "context_id")

    title = models.CharField("nomi", max_length=200)
    description = models.TextField("tavsif", blank=True)
    time_limit_min = models.PositiveIntegerField(
        "vaqt cheklovi (daqiqa)",
        null=True,
        blank=True,
        help_text="Bo'sh qoldirilsa — vaqt cheklanmaydi.",
    )
    max_attempts = models.PositiveIntegerField(
        "urinishlar soni", default=1, help_text="0 — cheklanmagan."
    )
    opens_at = models.DateTimeField("boshlanish sanasi", null=True, blank=True)
    closes_at = models.DateTimeField("tugash sanasi", null=True, blank=True)
    scoring = models.CharField("baholash usuli", max_length=32, choices=scoring_choices)
    selection_mode = models.CharField(
        "savollarni tanlash", max_length=8, choices=Selection.choices, default=Selection.MANUAL
    )
    shuffle = models.BooleanField("savollar tartibini aralashtirish", default=True)
    shuffle_choices = models.BooleanField("javob variantlarini aralashtirish", default=True)
    show_explanations = models.BooleanField("natijada izohlarni ko'rsatish", default=False)
    is_published = models.BooleanField("e'lon qilingan", default=False)
    questions = models.ManyToManyField(
        Question, through="QuizQuestion", related_name="quizzes", blank=True
    )

    objects = QuizQuerySet.as_manager()

    class Meta:
        verbose_name = "test"
        verbose_name_plural = "testlar"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["context_ct", "context_id"], name="quizkit_quiz_context_idx")
        ]

    def __str__(self) -> str:
        return self.title

    def save(self, *args, **kwargs):
        if not self.scoring:
            from quizkit.conf import quizkit_settings

            self.scoring = quizkit_settings.DEFAULT_SCORING
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        if self.opens_at and self.closes_at and self.closes_at <= self.opens_at:
            raise ValidationError(
                {"closes_at": "Tugash sanasi boshlanish sanasidan keyin bo'lsin."}
            )

    @property
    def is_random(self) -> bool:
        return self.selection_mode == self.Selection.RANDOM

    def is_open(self, now=None) -> bool:
        """Test hozir topshirish uchun ochiqmi."""
        now = now or timezone.now()
        if not self.is_published:
            return False
        if self.opens_at and now < self.opens_at:
            return False
        return not (self.closes_at and now >= self.closes_at)

    def get_scoring_strategy(self):
        from quizkit.scoring import get_scoring

        return get_scoring(self.scoring)

    @property
    def question_count(self) -> int:
        if self.is_random:
            return sum(r.count for r in self.rules.all())
        return self.quiz_questions.count()


class QuizQuestion(models.Model):
    """Qo'lda tanlangan savol va uning testdagi tartibi."""

    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="quiz_questions")
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="+")
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["quiz", "question"], name="quizkit_unique_quiz_question"
            )
        ]

    def __str__(self) -> str:
        return f"{self.quiz} #{self.order}"


class QuizRule(models.Model):
    """Tasodifiy tanlash qoidasi: "shu mavzudan N ta shu qiyinlikdagi savol"."""

    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="rules")
    topic_ct = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        related_name="+",
        null=True,
        blank=True,
        verbose_name="mavzu turi",
    )
    topic_id = models.PositiveBigIntegerField(
        "mavzu ID", null=True, blank=True, help_text="Bo'sh — istalgan mavzu."
    )
    topic = GenericForeignKey("topic_ct", "topic_id")
    difficulty = models.CharField(
        "qiyinlik",
        max_length=8,
        choices=Difficulty.choices,
        blank=True,
        help_text="Bo'sh — istalgan qiyinlik.",
    )
    count = models.PositiveIntegerField("soni", validators=[MinValueValidator(1)])

    class Meta:
        verbose_name = "tanlash qoidasi"
        verbose_name_plural = "tanlash qoidalari"
        ordering = ["id"]

    def __str__(self) -> str:
        topic = self.topic or "istalgan mavzu"
        level = self.get_difficulty_display() if self.difficulty else "istalgan qiyinlik"
        return f"{topic}: {self.count} ta ({level})"


# ---------------------------------------------------------------- Urinishlar


class Attempt(models.Model):
    class Status(models.TextChoices):
        IN_PROGRESS = "in_progress", "Davom etmoqda"
        SUBMITTED = "submitted", "Topshirilgan"
        EXPIRED = "expired", "Vaqt tugagan"

    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="attempts")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="quizkit_attempts"
    )
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    score = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    max_score = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.IN_PROGRESS)
    # Urinish boshlanganda tanlangan savollar va variantlar tartibi "muzlatiladi"
    question_order = models.JSONField(default=list)
    choice_order = models.JSONField(default=dict)

    class Meta:
        verbose_name = "urinish"
        verbose_name_plural = "urinishlar"
        ordering = ["-started_at"]

    def __str__(self) -> str:
        return f"{self.user} — {self.quiz}"


class Answer(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="+")
    selected_choices = models.ManyToManyField(Choice, blank=True, related_name="+")
    text_answer = models.CharField(max_length=500, blank=True)
    score = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    manual_override = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)

    class Meta:
        verbose_name = "javob"
        verbose_name_plural = "javoblar"
        constraints = [
            models.UniqueConstraint(
                fields=["attempt", "question"], name="quizkit_unique_attempt_question"
            )
        ]

    def __str__(self) -> str:
        return f"{self.attempt} — {self.question}"

    @property
    def final_score(self):
        return self.manual_override if self.manual_override is not None else self.score
