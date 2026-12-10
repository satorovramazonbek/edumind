"""quizkit modellari: savol (``Question``) va javob varianti (``Choice``).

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

from quizkit.conf import get_topic_model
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
