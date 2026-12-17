"""API serializer'lari.

To'g'ri javoblar (``is_correct``, qisqa javob matni, izoh) faqat o'qituvchi uchun mo'ljallangan
``QuestionSerializer`` da va yakunlangan urinish natijasida (o'qituvchi ruxsat bersa) uchraydi.
"""

from django.db import transaction
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.assessment import services as assessment
from apps.courses.models import Course, Topic
from apps.notifications.models import Notification
from apps.questionbank.models import ImportJob
from quizkit.models import Attempt, Choice, Question, QuestionType, Quiz, QuizRule
from quizkit.selectors import question_bank
from quizkit.services import set_manual_questions

# ---------------------------------------------------------------- Kurslar


class CourseSerializer(serializers.ModelSerializer):
    owner = serializers.CharField(source="owner.get_full_name", read_only=True)
    is_owner = serializers.SerializerMethodField()
    invite_code = serializers.SerializerMethodField(help_text="Faqat kurs egasiga ko'rinadi")
    student_count = serializers.IntegerField(read_only=True, default=0)
    topic_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Course
        fields = (
            "id",
            "title",
            "description",
            "is_active",
            "owner",
            "is_owner",
            "invite_code",
            "student_count",
            "topic_count",
            "created_at",
        )

    def get_is_owner(self, course) -> bool:
        user = self.context["request"].user
        return user.is_superuser or course.is_owned_by(user)

    def get_invite_code(self, course) -> str | None:
        return course.invite_code if self.get_is_owner(course) else None


class JoinCourseSerializer(serializers.Serializer):
    invite_code = serializers.CharField(max_length=16)


# ---------------------------------------------------------------- Savollar banki


class CourseTopicField(serializers.PrimaryKeyRelatedField):
    """Faqat shu kursning mavzulari. Kurs ``context["course"]`` dan olinadi."""

    def __init__(self, **kwargs):
        kwargs.setdefault("queryset", Topic.objects.none())
        super().__init__(**kwargs)

    def use_pk_only_optimization(self):
        return False  # topic — GenericForeignKey

    def get_queryset(self):
        course = self.context.get("course")
        return course.topics.all() if course else Topic.objects.none()


class ChoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Choice
        fields = ("id", "text", "is_correct")


class QuestionSerializer(serializers.ModelSerializer):
    """O'qituvchi uchun savol (to'g'ri javoblari bilan)."""

    topic = CourseTopicField(required=False, allow_null=True)
    topic_title = serializers.SerializerMethodField()
    choices = ChoiceSerializer(
        many=True, help_text="Qisqa javobli savolda — qabul qilinadigan javob matnlari"
    )

    class Meta:
        model = Question
        fields = (
            "id",
            "type",
            "text",
            "topic",
            "topic_title",
            "difficulty",
            "points",
            "explanation",
            "choices",
            "created_at",
        )

    def get_topic_title(self, question) -> str | None:
        return str(question.topic) if question.topic else None

    def validate(self, attrs):
        question_type = attrs.get("type", QuestionType.SINGLE)
        if question_type == QuestionType.SHORT:
            for choice in attrs["choices"]:
                choice["is_correct"] = True
        errors = Question(type=question_type).choice_errors([Choice(**c) for c in attrs["choices"]])
        if errors:
            raise serializers.ValidationError({"choices": errors})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        choices = validated_data.pop("choices")
        question = Question.objects.create(**validated_data)
        Choice.objects.bulk_create(
            Choice(question=question, order=order, **choice)
            for order, choice in enumerate(choices, start=1)
        )
        return question


class ImportUploadSerializer(serializers.Serializer):
    file = serializers.FileField(
        help_text=".xlsx, .csv, Aiken .txt yoki Moodle GIFT (.gift, .txt), 5 MB gacha"
    )


class ImportErrorSerializer(serializers.Serializer):
    row = serializers.IntegerField(allow_null=True)
    message = serializers.CharField()


class ImportJobSerializer(serializers.ModelSerializer):
    error_rows = ImportErrorSerializer(many=True, read_only=True)
    new_topics = serializers.ListField(child=serializers.CharField(), read_only=True)

    class Meta:
        model = ImportJob
        fields = (
            "id",
            "original_name",
            "format",
            "status",
            "total_rows",
            "valid_rows",
            "imported_count",
            "error_rows",
            "new_topics",
            "created_at",
        )
        read_only_fields = fields


# ---------------------------------------------------------------- Testlar


class QuizRuleSerializer(serializers.ModelSerializer):
    topic = CourseTopicField(required=False, allow_null=True)

    class Meta:
        model = QuizRule
        fields = ("topic", "difficulty", "count")


class QuizSerializer(serializers.ModelSerializer):
    question_count = serializers.SerializerMethodField()
    question_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        write_only=True,
        required=False,
        help_text="selection_mode=manual: kurs bankidagi savollar, kerakli tartibda",
    )
    rules = QuizRuleSerializer(
        many=True,
        write_only=True,
        required=False,
        help_text="selection_mode=random: tasodifiy tanlash qoidalari",
    )

    class Meta:
        model = Quiz
        fields = (
            "id",
            "title",
            "description",
            "selection_mode",
            "scoring",
            "time_limit_min",
            "max_attempts",
            "opens_at",
            "closes_at",
            "shuffle",
            "shuffle_choices",
            "show_explanations",
            "is_published",
            "question_count",
            "question_ids",
            "rules",
        )
        read_only_fields = ("is_published",)
        extra_kwargs = {
            "scoring": {"required": False},
            "time_limit_min": {"min_value": 1},
        }

    def get_question_count(self, quiz) -> int:
        # Ro'yxatda annotatsiya ishlatiladi (N+1 so'rovsiz)
        if not quiz.is_random and hasattr(quiz, "manual_count"):
            return quiz.manual_count
        return quiz.question_count

    def validate(self, attrs):
        opens_at, closes_at = attrs.get("opens_at"), attrs.get("closes_at")
        if opens_at and closes_at and closes_at <= opens_at:
            raise serializers.ValidationError(
                {"closes_at": "Tugash sanasi boshlanish sanasidan keyin bo'lsin."}
            )
        is_random = attrs.get("selection_mode") == Quiz.Selection.RANDOM
        if is_random and attrs.get("question_ids"):
            raise serializers.ValidationError(
                {"question_ids": "Tasodifiy testda savollar qoida bo'yicha tanlanadi."}
            )
        if not is_random and attrs.get("rules"):
            raise serializers.ValidationError(
                {"rules": "Qoidalar faqat selection_mode=random bo'lganda beriladi."}
            )
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        question_ids = list(dict.fromkeys(validated_data.pop("question_ids", [])))
        rules = validated_data.pop("rules", [])
        quiz = Quiz.objects.create(**validated_data)
        if question_ids:
            found = question_bank(quiz).filter(pk__in=question_ids).values_list("pk", flat=True)
            missing = sorted(set(question_ids) - set(found))
            if missing:
                raise serializers.ValidationError(
                    {"question_ids": f"Kurs bankida bunday savollar yo'q: {missing}"}
                )
            set_manual_questions(quiz, question_ids)
        for rule in rules:
            QuizRule.objects.create(quiz=quiz, **rule)
        return quiz


# ---------------------------------------------------------------- Test topshirish


class AttemptChoiceSerializer(serializers.Serializer):
    """Talabaga ko'rinadigan variant: ``is_correct`` ataylab yo'q."""

    id = serializers.IntegerField()
    text = serializers.CharField()


class AttemptQuestionSerializer(serializers.Serializer):
    """Yechilayotgan testdagi savol: to'g'ri javob, izoh va qisqa javob matni yuborilmaydi."""

    number = serializers.IntegerField()
    id = serializers.IntegerField(source="question.pk")
    type = serializers.ChoiceField(source="question.type", choices=QuestionType.choices)
    text = serializers.CharField(source="question.text")
    points = serializers.DecimalField(source="question.points", max_digits=6, decimal_places=2)
    choices = serializers.SerializerMethodField()
    selected_choices = serializers.SerializerMethodField()
    text_answer = serializers.CharField()

    @extend_schema_field(AttemptChoiceSerializer(many=True))
    def get_choices(self, item):
        # Qisqa javobli savolning variantlari — to'g'ri javobning o'zi
        if item.question.is_short:
            return []
        return AttemptChoiceSerializer(item.choices, many=True).data

    def get_selected_choices(self, item) -> list[int]:
        return sorted(item.selected_ids)


class AttemptSerializer(serializers.ModelSerializer):
    quiz_title = serializers.CharField(source="quiz.title", read_only=True)
    deadline = serializers.SerializerMethodField()
    remaining_seconds = serializers.SerializerMethodField()
    questions = serializers.SerializerMethodField()

    class Meta:
        model = Attempt
        fields = (
            "id",
            "quiz",
            "quiz_title",
            "status",
            "started_at",
            "deadline",
            "remaining_seconds",
            "questions",
        )
        read_only_fields = fields

    @extend_schema_field(serializers.DateTimeField(allow_null=True))
    def get_deadline(self, attempt):
        deadline = assessment.attempt_deadline(attempt)
        return serializers.DateTimeField().to_representation(deadline) if deadline else None

    def get_remaining_seconds(self, attempt) -> int | None:
        return assessment.remaining_seconds(attempt)

    @extend_schema_field(AttemptQuestionSerializer(many=True))
    def get_questions(self, attempt):
        return AttemptQuestionSerializer(assessment.attempt_items(attempt), many=True).data


class AnswerInputSerializer(serializers.Serializer):
    question = serializers.IntegerField()
    choices = serializers.ListField(
        child=serializers.IntegerField(), required=False, default=list, help_text="Variant ID'lari"
    )
    text = serializers.CharField(
        required=False,
        default="",
        allow_blank=True,
        max_length=assessment.TEXT_ANSWER_MAX_LENGTH,
        help_text="Faqat qisqa javobli savol uchun",
    )


class SaveAnswersSerializer(serializers.Serializer):
    answers = AnswerInputSerializer(many=True, allow_empty=False)

    def validate_answers(self, answers):
        ids = [a["question"] for a in answers]
        if len(set(ids)) != len(ids):
            raise serializers.ValidationError("Bitta savolga bir nechta javob yuborilgan.")
        return answers

    def to_submitted(self) -> dict[int, assessment.SubmittedAnswer]:
        return {
            a["question"]: assessment.SubmittedAnswer(choice_ids=a["choices"], text=a["text"])
            for a in self.validated_data["answers"]
        }


class SavedAnswersSerializer(serializers.Serializer):
    changed = serializers.IntegerField(help_text="O'zgargan javoblar soni")
    remaining_seconds = serializers.IntegerField(allow_null=True)


# ---------------------------------------------------------------- Natija


class AttemptSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Attempt
        fields = ("id", "quiz", "status", "started_at", "finished_at", "score", "max_score")
        read_only_fields = fields


class ResultRowSerializer(serializers.Serializer):
    """``context["show_key"]`` bo'lmasa, to'g'ri javob va izoh ``null`` qaytadi."""

    number = serializers.IntegerField(source="item.number")
    question = serializers.IntegerField(source="question.pk")
    type = serializers.ChoiceField(source="question.type", choices=QuestionType.choices)
    text = serializers.CharField(source="question.text")
    status = serializers.ChoiceField(choices=["correct", "partial", "wrong", "unanswered"])
    score = serializers.DecimalField(max_digits=6, decimal_places=2)
    points = serializers.DecimalField(max_digits=6, decimal_places=2)
    overridden = serializers.BooleanField(help_text="Ballni o'qituvchi qo'lda qo'ygan")
    selected = serializers.SerializerMethodField(help_text="Tanlangan variantlar matni")
    text_answer = serializers.CharField(source="item.text_answer")
    correct_answers = serializers.SerializerMethodField()
    explanation = serializers.SerializerMethodField()

    def get_selected(self, row) -> list[str]:
        return [c.text for c in row.item.choices if c.pk in row.item.selected_ids]

    def get_correct_answers(self, row) -> list[str] | None:
        if not self.context.get("show_key"):
            return None
        return [c.text for c in row.item.choices if c.is_correct]

    def get_explanation(self, row) -> str | None:
        return row.question.explanation if self.context.get("show_key") else None


class AttemptResultSerializer(serializers.Serializer):
    attempt = AttemptSummarySerializer()
    student = serializers.CharField(source="attempt.user.get_full_name")
    percent = serializers.IntegerField()
    correct_count = serializers.IntegerField()
    wrong_count = serializers.IntegerField(help_text="Noto'g'ri yoki qisman to'g'ri")
    unanswered_count = serializers.IntegerField()
    rows = ResultRowSerializer(many=True)


# ---------------------------------------------------------------- Hisobot


class ReportStudentSerializer(serializers.Serializer):
    id = serializers.IntegerField(source="student.pk")
    full_name = serializers.CharField(source="student.get_full_name")
    email = serializers.EmailField(source="student.email")
    status = serializers.ChoiceField(choices=["submitted", "in_progress", "not_started"])
    attempts = serializers.IntegerField()
    best_attempt = AttemptSummarySerializer(source="best", allow_null=True)
    percent = serializers.IntegerField(allow_null=True)


class ReportQuestionSerializer(serializers.Serializer):
    id = serializers.IntegerField(source="question.pk")
    text = serializers.CharField(source="question.text")
    asked = serializers.IntegerField()
    correct = serializers.IntegerField()
    wrong = serializers.IntegerField()
    unanswered = serializers.IntegerField()
    error_rate = serializers.IntegerField(help_text="Foizda")


class QuizReportSerializer(serializers.Serializer):
    quiz = serializers.IntegerField(source="quiz.pk")
    title = serializers.CharField(source="quiz.title")
    student_count = serializers.SerializerMethodField()
    submitted_count = serializers.SerializerMethodField()
    finished_attempts = serializers.IntegerField()
    average_score = serializers.DecimalField(max_digits=8, decimal_places=2, allow_null=True)
    average_percent = serializers.IntegerField(allow_null=True)
    hardest_questions = ReportQuestionSerializer(source="hardest", many=True)
    students = ReportStudentSerializer(many=True)

    def get_student_count(self, report) -> int:
        return len(report.students)

    def get_submitted_count(self, report) -> int:
        return len(report.submitted)


# ---------------------------------------------------------------- Bildirishnomalar


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ("id", "event", "title", "body", "url", "is_read", "created_at")
        read_only_fields = fields
