"""Paketning mustaqil view'lari (EduMind'siz loyihalar uchun).

Loyiha o'z view'larini yozishi mumkin; bu yerdagilar paket ``include("quizkit.urls")``
bilan darhol ishlashini ko'rsatadi. Shablonlarni ``templates/quizkit/`` da qayta yozing.
"""

from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import DetailView, ListView

from .conf import quizkit_settings
from .models import Quiz


class BaseTemplateMixin:
    def get_context_data(self, **kwargs):
        kwargs.setdefault("quizkit_base", quizkit_settings.BASE_TEMPLATE)
        return super().get_context_data(**kwargs)


class QuizListView(LoginRequiredMixin, BaseTemplateMixin, ListView):
    template_name = "quizkit/quiz_list.html"
    context_object_name = "quizzes"

    def get_queryset(self):
        return Quiz.objects.published().prefetch_related("rules")


class QuizDetailView(LoginRequiredMixin, BaseTemplateMixin, DetailView):
    template_name = "quizkit/quiz_detail.html"
    context_object_name = "quiz"

    def get_queryset(self):
        return Quiz.objects.published().prefetch_related("rules")
