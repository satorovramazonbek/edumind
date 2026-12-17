"""Hisobotlar: o'qituvchi paneli va talabaning mavzular grafigi.

View'lar yupqa: hisoblash ``services.py`` da."""

from django.contrib.auth.mixins import PermissionRequiredMixin
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils.functional import cached_property
from django.views import View
from django.views.generic import TemplateView

from apps.core.export import file_response
from apps.core.mixins import CourseMemberRequiredMixin, CourseOwnerRequiredMixin
from apps.courses.models import Course
from apps.quizzes.views import QuizObjectMixin

from . import services


class ReportAccessMixin(CourseOwnerRequiredMixin, PermissionRequiredMixin):
    """Faqat kurs egasi (yoki administrator) va natijalarni ko'rish ruxsati bilan."""

    permission_required = "quizkit.view_attempt"


class CourseReportView(ReportAccessMixin, TemplateView):
    template_name = "reports/course_report.html"

    def get_course_queryset(self):
        return Course.objects.select_related("owner")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["summaries"] = services.course_report(self.course)
        return ctx


class QuizReportMixin(QuizObjectMixin, ReportAccessMixin):
    @cached_property
    def report(self) -> services.QuizReport:
        return services.quiz_report(self.quiz, self.course)


class QuizReportView(QuizReportMixin, TemplateView):
    template_name = "reports/quiz_report.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(quiz=self.quiz, report=self.report)
        return ctx


class QuizReportExportView(QuizReportMixin, View):
    """``?format=xlsx|csv&kind=results|questions``"""

    def get(self, request, *args, **kwargs):
        fmt = request.GET.get("format", "xlsx")
        kind = request.GET.get("kind", "results")
        try:
            export = services.export_quiz_report(self.report, fmt, kind)
        except ValidationError as exc:
            raise Http404(exc.messages[0]) from exc
        return file_response(export)


class StudentTopicsMixin:
    template_name = "reports/student_topics.html"

    def get_course_queryset(self):
        return Course.objects.select_related("owner")

    def get_student(self):
        raise NotImplementedError

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["report"] = services.student_topic_report(self.course, self.get_student())
        return ctx


class MyTopicsReportView(StudentTopicsMixin, CourseMemberRequiredMixin, TemplateView):
    """Talaba o'zining mavzular kesimidagi natijalarini ko'radi."""

    def test_func(self) -> bool:
        return self.course.students.filter(pk=self.request.user.pk).exists()

    def get_student(self):
        return self.request.user


class StudentTopicsReportView(StudentTopicsMixin, ReportAccessMixin, TemplateView):
    """O'qituvchi kursdagi istalgan talabaning mavzular grafigini ko'radi."""

    def get_student(self):
        return get_object_or_404(self.course.students, pk=self.kwargs["student_pk"])

    def get_context_data(self, **kwargs):
        kwargs["teacher_view"] = True
        return super().get_context_data(**kwargs)
