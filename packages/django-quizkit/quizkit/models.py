"""quizkit modellari.

Paket loyihaning modellariga to'g'ridan-to'g'ri bog'lanmaydi:

* foydalanuvchi — ``settings.AUTH_USER_MODEL``;
* kontekst (masalan, kurs) — ``GenericForeignKey`` (``context``);
* mavzu — ``GenericForeignKey`` (``topic``); ruxsat etilgan model
  ``QUIZKIT["TOPIC_MODEL"]`` sozlamasida ko'rsatiladi.
"""

from __future__ import annotations

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from .scoring import scoring_choices


class QuestionType(models.TextChoices):
    SINGLE = "single", "Bir javobli"
    MULTIPLE = "multiple", "Ko'p javobli"
    TRUE_FALSE = "true_false", "To'g'ri / noto'g'ri"
    SHORT = "short", "Qisqa javob"


class Difficulty(models.TextChoices):
    EASY = "easy", "Oson"
    MEDIUM = "medium", "O'rta"
    HARD = "hard", "Qiyin"


class GenericRelatedQuerySet(models.QuerySet):
    """``context`` va ``topic`` generic bog'lanishlari bo'yicha filtrlar."""

    def for_context(self, obj):
        ct = ContentType.objects.get_for_model(obj)
        return self.filter(context_type=ct, context_id=obj.pk)

    def for_topic(self, obj):
        if obj is None:
            return self
        ct = ContentType.objects.get_for_model(obj)
        return self.filter(topic_type=ct, topic_id=obj.pk)


class ContextMixin(models.Model):
    """Obyektni istalgan "kontekst" modeliga (masalan, kursga) bog'laydi."""

    context_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="kontekst turi",
    )
    context_id = models.PositiveBigIntegerField("kontekst ID", null=True, blank=True)
    context = GenericForeignKey("context_type", "context_id")

    class Meta:
        abstract = True


class TopicMixin(models.Model):
    topic_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="mavzu turi",
    )
    topic_id = models.PositiveBigIntegerField("mavzu ID", null=True, blank=True)
    topic = GenericForeignKey("topic_type", "topic_id")

    class Meta:
        abstract = True


# ---------------------------------------------------------------- Savollar


class Question(ContextMixin, TopicMixin):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="quizkit_questions",
        verbose_name="muallif",
    )
    type = models.CharField("turi", max_length=16, choices=QuestionType.choices)
    text = models.TextField("savol matni")
    difficulty = models.CharField(
        "qiyinlik", max_length=8, choices=Difficulty.choices, default=Difficulty.MEDIUM
    )
    explanation = models.TextField("izoh", blank=True)
    points = models.DecimalField(
        "ball",
        max_digits=6,
        decimal_places=2,
        default=1,
        validators=[MinValueValidator(0)],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = GenericRelatedQuerySet.as_manager()

    class Meta:
        verbose_name = "savol"
        verbose_name_plural = "savollar"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["context_type", "context_id"]),
            models.Index(fields=["topic_type", "topic_id", "difficulty"]),
        ]

    def __str__(self):
        return self.text if len(self.text) <= 60 else self.text[:57] + "..."

    @property
    def is_short(self) -> bool:
        return self.type == QuestionType.SHORT


class Choice(models.Model):
    """Javob varianti. Qisqa javobli savolda — qabul qilinadigan javob matni."""

    question = models.ForeignKey(
        Question, on_delete=models.CASCADE, related_name="choices", verbose_name="savol"
    )
    text = models.CharField("matn", max_length=500)
    is_correct = models.BooleanField("to'g'ri", default=False)
    order = models.PositiveIntegerField("tartib", default=0)

    class Meta:
        verbose_name = "javob varianti"
        verbose_name_plural = "javob variantlari"
        ordering = ["order", "id"]

    def __str__(self):
        return self.text


# ---------------------------------------------------------------- Testlar


class QuizQuerySet(GenericRelatedQuerySet):
    def published(self):
        return self.filter(is_published=True)


class Quiz(ContextMixin):
    class Selection(models.TextChoices):
        MANUAL = "manual", "Savollarni qo'lda tanlash"
        RANDOM = "random", "Qoida bo'yicha tasodifiy tanlash"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="quizkit_quizzes",
        verbose_name="muallif",
    )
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
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = QuizQuerySet.as_manager()

    class Meta:
        verbose_name = "test"
        verbose_name_plural = "testlar"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["context_type", "context_id"])]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.scoring:
            from .conf import quizkit_settings

            self.scoring = quizkit_settings.DEFAULT_SCORING
        super().save(*args, **kwargs)

    def clean(self):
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
        from .scoring import get_scoring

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

    def __str__(self):
        return f"{self.quiz} #{self.order}"


class QuizRule(TopicMixin):
    """Tasodifiy tanlash qoidasi: "shu mavzudan N ta shu qiyinlikdagi savol"."""

    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="rules")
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

    def __str__(self):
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

    def __str__(self):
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

    def __str__(self):
        return f"{self.attempt} — {self.question}"

    @property
    def final_score(self):
        return self.manual_override if self.manual_override is not None else self.score
