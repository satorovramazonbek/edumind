"""REST API view'lari. Yupqa: mantiq questionbank, assessment va reports servislarida."""

from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils.functional import cached_property
from django.utils.text import slugify
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from apps.assessment import services as assessment
from apps.core.export import file_response
from apps.courses.forms import JoinCourseForm
from apps.courses.models import Course
from apps.notifications.models import Notification
from apps.questionbank import services as bank
from apps.questionbank.filters import QuestionFilter
from apps.reports import services as reports
from quizkit.models import Attempt, Question, Quiz

from . import serializers as s
from .exceptions import Conflict, service_errors
from .permissions import (
    HasModelPermissions,
    IsAttemptOwner,
    IsAttemptOwnerOrCourseOwner,
    IsCourseMember,
    IsCourseOwner,
    IsCourseOwnerOrReadOnlyMember,
    is_course_owner,
)

# ---------------------------------------------------------------- Mixinlar


def quiz_course(quiz: Quiz) -> Course | None:
    return quiz.context if isinstance(quiz.context, Course) else None


class CourseAPIMixin:
    """``self.course`` — URL'dagi ``course_pk`` bo'yicha."""

    @cached_property
    def course(self) -> Course:
        return get_object_or_404(
            Course.objects.select_related("owner"), pk=self.kwargs["course_pk"]
        )

    @property
    def is_schema(self) -> bool:
        """Swagger sxemasi yaratilmoqda: URL parametrlari (kurs) yo'q."""
        return getattr(self, "swagger_fake_view", False)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if not self.is_schema:
            context["course"] = self.course
        return context


class QuizAPIMixin:
    """``self.quiz`` va uning kursi. E'lon qilinmagan test faqat kurs egasiga ko'rinadi."""

    @cached_property
    def quiz(self) -> Quiz:
        quiz = get_object_or_404(Quiz, pk=self.kwargs["pk"])
        course = quiz_course(quiz)
        if course is None or not (quiz.is_published or is_course_owner(self.request.user, course)):
            raise Http404
        return quiz

    @property
    def course(self) -> Course:
        return self.quiz.context


class AttemptAPIMixin:
    @cached_property
    def attempt(self) -> Attempt:
        return get_object_or_404(
            Attempt.objects.select_related("quiz", "user"), pk=self.kwargs["pk"]
        )

    @cached_property
    def course(self) -> Course | None:
        return quiz_course(self.attempt.quiz)


# ---------------------------------------------------------------- Autentifikatsiya


class LoginView(TokenObtainPairView):
    """Email va parol bilan JWT olish (parol tanlashga qarshi so'rovlar soni cheklangan)."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


# ---------------------------------------------------------------- Kurslar


class CourseListCreateView(generics.ListCreateAPIView):
    """Foydalanuvchining kurslari; o'qituvchi yangi kurs yaratadi."""

    serializer_class = s.CourseSerializer
    permission_classes = [IsAuthenticated, HasModelPermissions]
    required_permissions = {"GET": ["courses.view_course"], "POST": ["courses.add_course"]}

    def get_queryset(self):
        return Course.objects.for_user(self.request.user).with_counts()

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class JoinCourseView(APIView):
    """Talaba taklif kodi bilan kursga qo'shiladi (201 — yangi, 200 — allaqachon a'zo)."""

    permission_classes = [IsAuthenticated, HasModelPermissions]
    required_permissions = {"POST": ["courses.join_course"]}

    @extend_schema(
        request=s.JoinCourseSerializer, responses={200: s.CourseSerializer, 201: s.CourseSerializer}
    )
    def post(self, request):
        if not request.user.is_student:
            self.permission_denied(request, message="Kursga faqat talaba qo'shiladi.")
        serializer = s.JoinCourseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        form = JoinCourseForm(serializer.validated_data)
        if not form.is_valid():
            raise ValidationError(form.errors)
        created = form.course.enroll(request.user)
        course = Course.objects.with_counts().get(pk=form.course.pk)
        return Response(
            s.CourseSerializer(course, context={"request": request}).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


# ---------------------------------------------------------------- Savollar banki


class CourseFilterBackend(DjangoFilterBackend):
    """``QuestionFilter`` mavzularni cheklash uchun kursni talab qiladi."""

    def get_filterset_kwargs(self, request, queryset, view):
        return {**super().get_filterset_kwargs(request, queryset, view), "course": view.course}


class QuestionBankMixin(CourseAPIMixin):
    permission_classes = [IsAuthenticated, HasModelPermissions, IsCourseOwner]
    serializer_class = s.QuestionSerializer
    filter_backends = [CourseFilterBackend]
    filterset_class = QuestionFilter

    def get_queryset(self):
        if self.is_schema:
            return Question.objects.none()
        return Question.objects.for_context(self.course)


class QuestionListCreateView(QuestionBankMixin, generics.ListCreateAPIView):
    """Kurs savollari: ``q``, ``topic``, ``difficulty``, ``type`` filtrlari; yangi savol."""

    required_permissions = {"GET": ["quizkit.view_question"], "POST": ["quizkit.add_question"]}

    def get_queryset(self):
        return super().get_queryset().with_choices().prefetch_related("topic")

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user, context=self.course)


IMPORT_PERMISSIONS = ["quizkit.add_question", "questionbank.add_importjob"]


class QuestionImportView(CourseAPIMixin, APIView):
    """Faylni tekshiradi va ko'rib chiqish natijasini qaytaradi.

    Savollar hali saqlanmaydi — buning uchun ``.../import/{job_pk}/confirm/`` chaqiriladi.
    """

    permission_classes = [IsAuthenticated, HasModelPermissions, IsCourseOwner]
    required_permissions = {"POST": IMPORT_PERMISSIONS}
    parser_classes = [MultiPartParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "import"

    @extend_schema(request=s.ImportUploadSerializer, responses={201: s.ImportJobSerializer})
    def post(self, request, course_pk):
        serializer = s.ImportUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with service_errors("file"):
            job = bank.create_import_job(
                serializer.validated_data["file"], self.course, request.user
            )
        return Response(s.ImportJobSerializer(job).data, status=status.HTTP_201_CREATED)


class QuestionImportConfirmView(CourseAPIMixin, APIView):
    """Ko'rib chiqilgan importdagi to'g'ri qatorlarni savollar bankiga saqlaydi."""

    permission_classes = [IsAuthenticated, HasModelPermissions, IsCourseOwner]
    required_permissions = {"POST": IMPORT_PERMISSIONS}

    @extend_schema(request=None, responses=s.ImportJobSerializer)
    def post(self, request, course_pk, job_pk):
        job = get_object_or_404(self.course.import_jobs, pk=job_pk)
        if not job.is_pending:
            raise Conflict("Bu import allaqachon yakunlangan.")
        with service_errors():
            bank.confirm_import_job(job, request.user)
        return Response(s.ImportJobSerializer(job).data)


class QuestionExportView(QuestionBankMixin, generics.GenericAPIView):
    """Savollarni (filtr bilan) faylga eksport qilish."""

    required_permissions = {"GET": ["quizkit.view_question"]}
    pagination_class = None

    @extend_schema(
        parameters=[OpenApiParameter("format", enum=list(bank.EXPORT_FORMATS), default="xlsx")],
        responses={(200, "application/octet-stream"): OpenApiTypes.BINARY},
    )
    def get(self, request, course_pk):
        questions = self.filter_queryset(self.get_queryset())
        fmt = request.query_params.get("format", "xlsx")
        basename = f"savollar_{slugify(self.course.title) or self.course.pk}"
        with service_errors("format"):
            export = bank.export_questions(questions, fmt, basename)
        return file_response(export)


# ---------------------------------------------------------------- Testlar


class QuizListCreateView(CourseAPIMixin, generics.ListCreateAPIView):
    """Kurs testlari (talabaga faqat e'lon qilinganlari); o'qituvchi yangi test yaratadi.

    Yangi test qoralama bo'ladi, e'lon qilish — sayt orqali.
    """

    serializer_class = s.QuizSerializer
    permission_classes = [IsAuthenticated, HasModelPermissions, IsCourseOwnerOrReadOnlyMember]
    required_permissions = {"GET": ["quizkit.view_quiz"], "POST": ["quizkit.add_quiz"]}

    def get_queryset(self):
        if self.is_schema:
            return Quiz.objects.none()
        quizzes = (
            Quiz.objects.for_context(self.course)
            .annotate(manual_count=Count("quiz_questions", distinct=True))
            .prefetch_related("rules")
            .order_by("-created_at", "-id")
        )
        if is_course_owner(self.request.user, self.course):
            return quizzes
        return quizzes.filter(is_published=True)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user, context=self.course)


class AttemptStartView(QuizAPIMixin, APIView):
    """Testni boshlaydi yoki davom etayotgan urinishni saqlangan javoblari bilan qaytaradi."""

    permission_classes = [IsAuthenticated, HasModelPermissions, IsCourseMember]
    required_permissions = {"POST": ["quizkit.add_attempt"]}

    @extend_schema(request=None, responses={201: s.AttemptSerializer})
    def post(self, request, pk):
        with service_errors():
            attempt = assessment.start_attempt(self.quiz, request.user)
        return Response(s.AttemptSerializer(attempt).data, status=status.HTTP_201_CREATED)


class QuizReportView(QuizAPIMixin, APIView):
    """Test statistikasi: o'rtacha ball, eng ko'p xato qilingan savollar, talabalar holati."""

    permission_classes = [IsAuthenticated, HasModelPermissions, IsCourseOwner]
    required_permissions = {"GET": ["quizkit.view_attempt"]}

    @extend_schema(responses=s.QuizReportSerializer)
    def get(self, request, pk):
        return Response(s.QuizReportSerializer(reports.quiz_report(self.quiz, self.course)).data)


# ---------------------------------------------------------------- Urinish


class AttemptAnswersView(AttemptAPIMixin, APIView):
    """Faqat yuborilgan savollar javobini saqlaydi; urinish yopilgan bo'lsa 409."""

    permission_classes = [IsAuthenticated, IsAttemptOwner]

    @extend_schema(request=s.SaveAnswersSerializer, responses=s.SavedAnswersSerializer)
    def patch(self, request, pk):
        serializer = s.SaveAnswersSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with service_errors("answers"):
            changed = assessment.update_answers(self.attempt, serializer.to_submitted())
        return Response(
            {"changed": changed, "remaining_seconds": assessment.remaining_seconds(self.attempt)}
        )


class AttemptSubmitView(AttemptAPIMixin, APIView):
    """Saqlangan javoblar bilan testni topshiradi va baholaydi."""

    permission_classes = [IsAuthenticated, IsAttemptOwner]

    @extend_schema(request=None, responses=s.AttemptSummarySerializer)
    def post(self, request, pk):
        with service_errors():
            attempt = assessment.submit_attempt(self.attempt)
        return Response(s.AttemptSummarySerializer(attempt).data)


class AttemptResultView(AttemptAPIMixin, APIView):
    """Yakunlangan urinish natijasi. To'g'ri javoblar talabaga faqat o'qituvchi ruxsat bersa."""

    permission_classes = [IsAuthenticated, HasModelPermissions, IsAttemptOwnerOrCourseOwner]
    required_permissions = {"GET": ["quizkit.view_attempt"]}

    @extend_schema(responses=s.AttemptResultSerializer)
    def get(self, request, pk):
        attempt = self.attempt
        assessment.finalize_expired(attempt)
        if attempt.status == Attempt.Status.IN_PROGRESS:
            raise Conflict("Urinish hali yakunlanmagan.")
        is_own = attempt.user_id == request.user.pk
        teacher_view = is_course_owner(request.user, self.course) and not is_own
        result = s.AttemptResultSerializer(
            assessment.build_result(attempt),
            context={"show_key": teacher_view or attempt.quiz.show_explanations},
        )
        return Response(result.data)


# ---------------------------------------------------------------- Bildirishnomalar


class NotificationListView(generics.ListAPIView):
    """Foydalanuvchining sayt ichidagi bildirishnomalari, yangisi birinchi. Filtr: ``is_read``."""

    serializer_class = s.NotificationSerializer
    queryset = Notification.objects.none()  # Swagger sxemasi uchun
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["is_read"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset
        return Notification.objects.inbox(self.request.user)
