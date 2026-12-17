"""Test topshirish sahifalari. View'lar yupqa: mantiq ``services.py`` da."""

from django.contrib import messages
from django.contrib.auth.mixins import (
    LoginRequiredMixin,
    PermissionRequiredMixin,
    UserPassesTestMixin,
)
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.functional import cached_property
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.generic import TemplateView

from apps.core.mixins import CourseMemberRequiredMixin, CourseOwnerRequiredMixin
from apps.courses.models import Course
from apps.quizzes.views import QuizObjectMixin
from quizkit.models import Attempt, QuestionType

from . import services
from .services import AssessmentError, AttemptClosedError

# ---------------------------------------------------------------- Mixinlar


class AttemptMixin(LoginRequiredMixin, UserPassesTestMixin):
    """URL'dagi ``pk`` bo'yicha urinish, uning testi va kursi."""

    @cached_property
    def attempt(self) -> Attempt:
        qs = Attempt.objects.select_related("quiz", "user")
        return get_object_or_404(qs, pk=self.kwargs["pk"])

    @cached_property
    def course(self) -> Course | None:
        context = self.attempt.quiz.context
        return context if isinstance(context, Course) else None

    @cached_property
    def is_course_owner(self) -> bool:
        user = self.request.user
        return user.is_superuser or bool(self.course and self.course.is_owned_by(user))

    @cached_property
    def is_attempt_owner(self) -> bool:
        user = self.request.user
        return (
            self.attempt.user_id == user.pk
            and self.course is not None
            and self.course.is_member(user)
        )

    def test_func(self) -> bool:
        return self.is_attempt_owner

    def result_url(self) -> str:
        return reverse("assessment:result", args=[self.attempt.pk])

    def take_url(self) -> str:
        return reverse("assessment:take", args=[self.attempt.pk])

    def get_context_data(self, **kwargs):
        kwargs.setdefault("attempt", self.attempt)
        kwargs.setdefault("quiz", self.attempt.quiz)
        kwargs.setdefault("course", self.course)
        return super().get_context_data(**kwargs)


def _closed_message(request, exc: AttemptClosedError) -> None:
    messages.warning(request, str(exc))


# ---------------------------------------------------------------- Talaba


class StartAttemptView(QuizObjectMixin, CourseMemberRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "quizkit.add_attempt"
    http_method_names = ["post"]

    def get_queryset(self):
        return super().get_queryset().filter(is_published=True)

    def post(self, request, *args, **kwargs):
        try:
            attempt = services.start_attempt(self.quiz, request.user)
        except AssessmentError as exc:
            messages.error(request, str(exc))
            return redirect(self.quiz_url())
        return redirect("assessment:take", attempt.pk)


# Keshlanmaydi: topshirilgandan keyin "Orqaga" bosilsa, eski savollar emas, natija ochiladi
@method_decorator(never_cache, name="dispatch")
class TakeAttemptView(AttemptMixin, TemplateView):
    template_name = "assessment/take.html"

    def get(self, request, *args, **kwargs):
        attempt = self.attempt
        if attempt.status != Attempt.Status.IN_PROGRESS:
            return redirect(self.result_url())
        if services.finalize_expired(attempt):
            messages.warning(request, "Vaqt tugadi, test avtomatik topshirildi.")
            return redirect(self.result_url())
        return super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        try:
            services.save_answers(self.attempt, request.POST)
        except AttemptClosedError as exc:
            _closed_message(request, exc)
            return redirect(self.result_url())
        messages.success(request, "Javoblar saqlandi.")
        return redirect(self.take_url())

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        items = services.attempt_items(self.attempt)
        ctx.update(
            items=items,
            answered=sum(1 for item in items if item.is_answered),
            remaining=services.remaining_seconds(self.attempt),
            deadline=services.attempt_deadline(self.attempt),
        )
        return ctx


class AutosaveView(AttemptMixin, View):
    """JS avtosaqlash: forma ma'lumotini qabul qilib, JSON qaytaradi."""

    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        try:
            changed = services.save_answers(self.attempt, request.POST)
        except AttemptClosedError as exc:
            return JsonResponse(
                {"ok": False, "message": str(exc), "redirect": self.result_url()}, status=409
            )
        return JsonResponse(
            {
                "ok": True,
                "changed": changed,
                "saved_at": timezone.now().isoformat(),
                "remaining": services.remaining_seconds(self.attempt),
            }
        )


class SubmitAttemptView(AttemptMixin, View):
    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        try:
            attempt = services.submit_attempt(self.attempt, request.POST)
        except AttemptClosedError as exc:
            _closed_message(request, exc)
            return redirect(self.result_url())
        if attempt.status == Attempt.Status.EXPIRED:
            messages.warning(request, "Vaqt tugadi, test avtomatik topshirildi.")
        else:
            messages.success(request, "Test topshirildi.")
        return redirect(self.result_url())


class AttemptResultView(AttemptMixin, TemplateView):
    """Natija: talaba o'z urinishini (yakunlangandan keyin), kurs egasi esa istalganini ko'radi."""

    template_name = "assessment/result.html"

    def test_func(self) -> bool:
        return self.is_attempt_owner or self.is_course_owner

    def get(self, request, *args, **kwargs):
        attempt = self.attempt
        if attempt.status == Attempt.Status.IN_PROGRESS:
            services.finalize_expired(attempt)
        if attempt.status == Attempt.Status.IN_PROGRESS:
            if self.is_attempt_owner:
                return redirect(self.take_url())
            messages.info(request, "Talaba testni hali yechmoqda.")
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        teacher_view = self.is_course_owner and not self.is_attempt_owner
        quiz = self.attempt.quiz
        ctx.update(
            result=services.build_result(self.attempt),
            teacher_view=teacher_view,
            # To'g'ri javoblar va izohlar talabaga faqat o'qituvchi ruxsat bersa ko'rsatiladi
            show_key=teacher_view or quiz.show_explanations,
            can_grade=teacher_view
            and self.attempt.status != Attempt.Status.IN_PROGRESS
            and self.request.user.has_perm("quizkit.change_answer"),
            attempts_left=None if teacher_view else services.attempts_left(quiz, self.attempt.user),
            topics_url=self.topics_url(teacher_view),
        )
        return ctx

    def topics_url(self, teacher_view: bool) -> str | None:
        """Talabaning mavzular grafigi (``reports``) — faqat talaba kursda bo'lsa."""
        course, student = self.course, self.attempt.user
        if course is None or not course.students.filter(pk=student.pk).exists():
            return None
        if teacher_view:
            return reverse("reports:student_topics", args=[course.pk, student.pk])
        return reverse("reports:my_topics", args=[course.pk])


# ---------------------------------------------------------------- O'qituvchi


class QuizAttemptsView(
    QuizObjectMixin, CourseOwnerRequiredMixin, PermissionRequiredMixin, TemplateView
):
    """Test bo'yicha barcha urinishlar."""

    permission_required = "quizkit.view_attempt"
    template_name = "assessment/quiz_attempts.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        quiz = self.quiz
        for attempt in quiz.attempts.filter(status=Attempt.Status.IN_PROGRESS).select_related(
            "quiz"
        ):
            services.finalize_expired(attempt)
        attempts = (
            quiz.attempts.select_related("user")
            .annotate(
                # Avtomatik 0 olgan, hali qo'lda ko'rilmagan qisqa javoblar
                needs_review=Count(
                    "answers",
                    filter=Q(
                        answers__question__type=QuestionType.SHORT,
                        answers__manual_override__isnull=True,
                        answers__score__lte=0,
                    )
                    & ~Q(answers__text_answer=""),
                )
            )
            .order_by("user__full_name", "-started_at")
        )
        ctx.update(quiz=quiz, attempts=attempts)
        return ctx


class ManualScoreView(AttemptMixin, PermissionRequiredMixin, View):
    """O'qituvchi qisqa javobli savolga ballni qo'lda qo'yadi."""

    permission_required = "quizkit.change_answer"
    http_method_names = ["post"]

    def test_func(self) -> bool:
        return self.is_course_owner

    def post(self, request, *args, **kwargs):
        answer = get_object_or_404(
            self.attempt.answers.select_related("question"), pk=kwargs["answer_pk"]
        )
        try:
            services.set_manual_score(answer, services.parse_score(request.POST.get("score")))
        except AssessmentError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, "Ball saqlandi, umumiy natija qayta hisoblandi.")
        return redirect(f"{self.result_url()}#answer-{answer.pk}")
