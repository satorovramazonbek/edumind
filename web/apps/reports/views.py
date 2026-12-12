"""O'qituvchi hisobotlari. View'lar yupqa: hisoblash ``services.py`` da."""

from django.contrib.auth.mixins import PermissionRequiredMixin
from django.core.exceptions import ValidationError
from django.http import Http404, HttpResponse
from django.utils.functional import cached_property
from django.views import View
from django.views.generic import TemplateView

from apps.core.mixins import CourseOwnerRequiredMixin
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
        response = HttpResponse(export.content, content_type=export.content_type)
        response["Content-Disposition"] = f'attachment; filename="{export.filename}"'
        return response
