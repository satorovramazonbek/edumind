"""Savollar banki sahifalari. Mantiq ``services.py`` da (Facade), view'lar yupqa."""

from django.contrib import messages
from django.contrib.auth.mixins import PermissionRequiredMixin
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.functional import cached_property
from django.utils.text import slugify
from django.views import View
from django.views.generic import DeleteView, FormView, ListView, TemplateView

from apps.core.mixins import CourseOwnerRequiredMixin
from apps.courses.models import Course
from quizkit.models import Difficulty, Question, QuestionType

from . import services
from .filters import QuestionFilter
from .forms import ImportForm, QuestionForm, make_choice_formset
from .models import ImportJob

PREVIEW_ROWS = 100


class BankMixin(CourseOwnerRequiredMixin, PermissionRequiredMixin):
    """Faqat kurs egasi (yoki administrator) va tegishli Django ruxsati bilan."""

    def get_course_queryset(self):
        return Course.objects.select_related("owner")

    def course_questions(self):
        return Question.objects.for_context(self.course)

    def bank_url(self):
        return reverse("questionbank:list", args=[self.course.pk])


class QuestionListView(BankMixin, ListView):
    permission_required = "quizkit.view_question"
    template_name = "questionbank/question_list.html"
    context_object_name = "questions"
    paginate_by = 20

    @cached_property
    def filterset(self):
        queryset = self.course_questions().with_choices().prefetch_related("topic")
        return QuestionFilter(self.request.GET or None, queryset=queryset, course=self.course)

    def get_queryset(self):
        return self.filterset.qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop("page", None)
        ctx.update(
            filter=self.filterset,
            querystring=params.urlencode(),
            total_count=self.course_questions().count(),
            export_formats=services.EXPORT_FORMATS,
        )
        return ctx


class QuestionFormView(BankMixin, TemplateView):
    """Savol va uning variantlarini bitta sahifada yaratish/tahrirlash."""

    template_name = "questionbank/question_form.html"

    def get_question(self) -> Question:
        raise NotImplementedError

    @cached_property
    def question(self) -> Question:
        return self.get_question()

    def get_forms(self, data=None):
        form = QuestionForm(data, instance=self.question, course=self.course)
        formset = make_choice_formset(question=self.question, data=data)
        return form, formset

    def get(self, request, *args, **kwargs):
        form, formset = self.get_forms()
        return self.render_to_response(self.get_context_data(form=form, formset=formset))

    def post(self, request, *args, **kwargs):
        form, formset = self.get_forms(request.POST)
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                question = form.save(commit=False)
                if not question.pk:
                    question.owner = request.user
                question.save()
                formset.instance = question
                formset.save()
            messages.success(request, self.success_message)
            if "save_and_new" in request.POST:
                return redirect("questionbank:create", course_pk=self.course.pk)
            return redirect(self.bank_url())
        return self.render_to_response(self.get_context_data(form=form, formset=formset))


class QuestionCreateView(QuestionFormView):
    permission_required = "quizkit.add_question"
    success_message = "Savol qo'shildi."

    def get_question(self):
        return Question(context=self.course)


class QuestionUpdateView(QuestionFormView):
    permission_required = "quizkit.change_question"
    success_message = "Savol saqlandi."

    def get_question(self):
        return get_object_or_404(self.course_questions(), pk=self.kwargs["pk"])


class QuestionDeleteView(BankMixin, DeleteView):
    permission_required = "quizkit.delete_question"
    template_name = "questionbank/question_confirm_delete.html"
    context_object_name = "question"

    def get_queryset(self):
        return self.course_questions()

    def get_success_url(self):
        return self.bank_url()

    def form_valid(self, form):
        messages.success(self.request, "Savol o'chirildi.")
        return super().form_valid(form)


# ---------- Import ----------


class ImportView(BankMixin, FormView):
    permission_required = ("quizkit.add_question", "questionbank.add_importjob")
    form_class = ImportForm
    template_name = "questionbank/import_upload.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["recent_jobs"] = self.course.import_jobs.select_related("created_by")[:10]
        ctx["sample_formats"] = services.IMPORT_FORMATS
        return ctx

    def form_valid(self, form):
        try:
            job = services.create_import_job(
                form.cleaned_data["file"], self.course, self.request.user
            )
        except ValidationError as exc:
            for message in exc.messages:
                form.add_error("file", message)
            return self.form_invalid(form)
        return redirect("questionbank:import_preview", course_pk=self.course.pk, job_pk=job.pk)


class ImportPreviewView(BankMixin, TemplateView):
    permission_required = ("quizkit.add_question", "questionbank.add_importjob")
    template_name = "questionbank/import_preview.html"

    @cached_property
    def job(self) -> ImportJob:
        return get_object_or_404(self.course.import_jobs, pk=self.kwargs["job_pk"])

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["job"] = self.job
        if self.job.is_pending:
            preview = services.preview_import_job(self.job)
            ctx["entries"] = [
                {
                    "row": e.row,
                    "question": e.question,
                    "type": QuestionType(e.question.type.value).label,
                    "difficulty": Difficulty(e.question.difficulty.value).label,
                }
                for e in preview.result.entries[:PREVIEW_ROWS]
            ]
            ctx["hidden_entries"] = max(len(preview.result.entries) - PREVIEW_ROWS, 0)
        return ctx

    def post(self, request, *args, **kwargs):
        if request.POST.get("action") == "cancel":
            services.cancel_import_job(self.job)
            messages.info(request, "Import bekor qilindi.")
            return redirect("questionbank:import", course_pk=self.course.pk)
        try:
            saved = services.confirm_import_job(self.job, request.user)
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
            return redirect(request.path)
        messages.success(request, f"{saved} ta savol import qilindi.")
        return redirect(self.bank_url())


# ---------- Eksport ----------


def file_response(export: services.ExportFile) -> HttpResponse:
    response = HttpResponse(export.content, content_type=export.content_type)
    response["Content-Disposition"] = f'attachment; filename="{export.filename}"'
    return response


class ExportView(BankMixin, View):
    permission_required = "quizkit.view_question"

    def get(self, request, *args, **kwargs):
        fmt = request.GET.get("format", "xlsx")
        if fmt not in services.EXPORT_FORMATS:
            raise Http404("Noma'lum format")
        filterset = QuestionFilter(
            request.GET or None, queryset=self.course_questions(), course=self.course
        )
        basename = f"savollar_{slugify(self.course.title) or self.course.pk}"
        return file_response(services.export_questions(filterset.qs, fmt, basename))


class SampleFileView(BankMixin, View):
    permission_required = "quizkit.add_question"

    def get(self, request, *args, **kwargs):
        fmt = request.GET.get("format", "xlsx")
        if fmt not in services.IMPORT_FORMATS:
            raise Http404("Noma'lum format")
        return file_response(services.sample_file(fmt))
