"""EduMind kursi ichida testlarni boshqarish (django-quizkit ustidagi yupqa qatlam)."""

from django.contrib import messages
from django.contrib.auth.mixins import PermissionRequiredMixin
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.functional import cached_property
from django.views import View
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
)

from apps.core.mixins import CourseMemberRequiredMixin, CourseOwnerRequiredMixin
from apps.courses.models import Course
from quizkit.models import Quiz
from quizkit.selectors import InsufficientQuestionsError, check_rules, question_bank, rule_queryset
from quizkit.services import (
    PublishError,
    preview_questions,
    publish_quiz,
    set_manual_questions,
    unpublish_quiz,
)

from .forms import QuestionFilterForm, QuizForm, QuizRuleForm


class CourseQuizMixin:
    """``self.course`` va kursga tegishli testlar."""

    def get_course_queryset(self):
        return Course.objects.select_related("owner")

    def course_quizzes(self):
        return Quiz.objects.for_context(self.course)

    @cached_property
    def is_owner(self) -> bool:
        user = self.request.user
        return user.is_superuser or self.course.is_owned_by(user)

    def get_context_data(self, **kwargs):
        kwargs.setdefault("is_owner", self.is_owner)
        return super().get_context_data(**kwargs)


class QuizObjectMixin(CourseQuizMixin):
    pk_url_kwarg = "quiz_pk"
    context_object_name = "quiz"

    def get_queryset(self):
        return self.course_quizzes()

    @cached_property
    def quiz(self):
        return get_object_or_404(self.get_queryset(), pk=self.kwargs["quiz_pk"])

    def get_object(self, queryset=None):
        return self.quiz

    def quiz_url(self):
        return reverse("quizzes:detail", args=[self.course.pk, self.quiz.pk])


# ---------------------------------------------------------------- Ro'yxat va CRUD


class QuizListView(CourseQuizMixin, CourseMemberRequiredMixin, ListView):
    template_name = "quizzes/quiz_list.html"
    context_object_name = "quizzes"

    def get_queryset(self):
        qs = (
            self.course_quizzes()
            .annotate(manual_count=Count("quiz_questions", distinct=True))
            .prefetch_related("rules")
        )
        return qs if self.is_owner else qs.filter(is_published=True)


class QuizCreateView(
    CourseQuizMixin, CourseOwnerRequiredMixin, PermissionRequiredMixin, CreateView
):
    permission_required = "quizkit.add_quiz"
    form_class = QuizForm
    template_name = "quizzes/quiz_form.html"

    def form_valid(self, form):
        form.instance.owner = self.request.user
        form.instance.context = self.course
        response = super().form_valid(form)
        messages.success(self.request, "Test yaratildi. Endi savollarni qo'shing.")
        return response

    def get_success_url(self):
        return reverse("quizzes:detail", args=[self.course.pk, self.object.pk])


class QuizUpdateView(
    QuizObjectMixin, CourseOwnerRequiredMixin, PermissionRequiredMixin, UpdateView
):
    permission_required = "quizkit.change_quiz"
    form_class = QuizForm
    template_name = "quizzes/quiz_form.html"

    def form_valid(self, form):
        messages.success(self.request, "Test sozlamalari saqlandi.")
        return super().form_valid(form)

    def get_success_url(self):
        return self.quiz_url()


class QuizDeleteView(
    QuizObjectMixin, CourseOwnerRequiredMixin, PermissionRequiredMixin, DeleteView
):
    permission_required = "quizkit.delete_quiz"
    template_name = "quizzes/quiz_confirm_delete.html"

    def form_valid(self, form):
        messages.success(self.request, f"“{self.quiz.title}” testi o'chirildi.")
        return super().form_valid(form)

    def get_success_url(self):
        return reverse("quizzes:list", args=[self.course.pk])


class QuizDetailView(QuizObjectMixin, CourseMemberRequiredMixin, DetailView):
    template_name = "quizzes/quiz_detail.html"

    def get_queryset(self):
        qs = super().get_queryset().prefetch_related("rules__topic")
        return qs if self.is_owner else qs.filter(is_published=True)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        quiz = self.quiz
        if not self.is_owner:
            return ctx
        if quiz.is_random:
            problems = {p.rule.pk: p.available for p in check_rules(quiz)}
            ctx["rules"] = [
                (rule, rule_queryset(quiz, rule).count(), problems.get(rule.pk))
                for rule in quiz.rules.all()
            ]
            ctx["rule_form"] = QuizRuleForm(course=self.course)
        else:
            ctx["selected_questions"] = [
                qq.question
                for qq in quiz.quiz_questions.select_related("question").prefetch_related(
                    "question__topic"
                )
            ]
        ctx["bank_size"] = question_bank(quiz).count()
        return ctx


# ---------------------------------------------------------------- Savollarni tanlash


class QuizQuestionsView(
    QuizObjectMixin, CourseOwnerRequiredMixin, PermissionRequiredMixin, TemplateView
):
    """Savollar bankidan qo'lda tanlash (filtr va qidiruv bilan)."""

    permission_required = "quizkit.change_quiz"
    template_name = "quizzes/quiz_questions.html"

    def get_filter_form(self):
        return QuestionFilterForm(self.request.GET or None, course=self.course)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        if self.quiz.is_random:
            raise Http404("Tasodifiy testda savollar qoida bo'yicha tanlanadi")
        form = self.get_filter_form()
        questions = form.filter(question_bank(self.quiz)).prefetch_related("topic")
        ctx.update(
            quiz=self.quiz,
            filter_form=form,
            questions=questions,
            selected_ids=set(self.quiz.quiz_questions.values_list("question_id", flat=True)),
        )
        return ctx

    def post(self, request, *args, **kwargs):
        if self.quiz.is_random:
            raise Http404
        bank_ids = set(question_bank(self.quiz).values_list("pk", flat=True))
        visible = {int(i) for i in request.POST.getlist("visible") if i.isdigit()} & bank_ids
        checked = {int(i) for i in request.POST.getlist("questions") if i.isdigit()} & visible
        current = list(self.quiz.quiz_questions.values_list("question_id", flat=True))
        # Filtrda ko'rinmagan savollar tanlovi o'zgarmaydi; tartib saqlanadi
        kept = [qid for qid in current if qid not in visible or qid in checked]
        new = sorted(checked - set(kept))
        set_manual_questions(self.quiz, kept + new)
        messages.success(request, f"Testda {len(kept) + len(new)} ta savol.")
        return redirect(self.quiz_url())


# ---------------------------------------------------------------- Qoidalar


class RuleCreateView(QuizObjectMixin, CourseOwnerRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "quizkit.add_quizrule"
    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        form = QuizRuleForm(request.POST, course=self.course)
        if form.is_valid():
            form.instance.quiz = self.quiz
            rule = form.save()
            available = rule_queryset(self.quiz, rule).count()
            if available < rule.count:
                messages.warning(
                    request, f"Qoida qo'shildi, lekin bankda faqat {available} ta mos savol bor."
                )
            else:
                messages.success(request, "Qoida qo'shildi.")
        else:
            errors = "; ".join(e for errs in form.errors.values() for e in errs)
            messages.error(request, f"Qoida qo'shilmadi: {errors}")
        return redirect(self.quiz_url())


class RuleDeleteView(QuizObjectMixin, CourseOwnerRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "quizkit.delete_quizrule"
    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        get_object_or_404(self.quiz.rules, pk=kwargs["rule_pk"]).delete()
        messages.success(request, "Qoida o'chirildi.")
        return redirect(self.quiz_url())


# ---------------------------------------------------------------- E'lon qilish va ko'rib chiqish


class PublishView(QuizObjectMixin, CourseOwnerRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "quizkit.change_quiz"
    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        if request.POST.get("action") == "unpublish":
            unpublish_quiz(self.quiz)
            messages.info(request, "Test e'londan olindi.")
        else:
            try:
                publish_quiz(self.quiz)
                messages.success(request, "Test e'lon qilindi.")
            except PublishError as exc:
                for error in exc.errors:
                    messages.error(request, error)
        return redirect(self.quiz_url())


class QuizPreviewView(QuizObjectMixin, CourseOwnerRequiredMixin, TemplateView):
    """O'qituvchi uchun: talabaga tushishi mumkin bo'lgan variant (to'g'ri javoblar bilan)."""

    template_name = "quizzes/quiz_preview.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["quiz"] = self.quiz
        try:
            ctx["items"] = preview_questions(self.quiz)
        except InsufficientQuestionsError as exc:
            ctx["error"] = str(exc)
        return ctx
