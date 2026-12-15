"""Savollar ro'yxati filtri (django-filter)."""

import django_filters
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field

from apps.courses.models import Topic
from quizkit.models import Difficulty, Question, QuestionType


class QuestionFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="filter_search", label="Qidiruv")
    topic = django_filters.ModelChoiceFilter(
        queryset=Topic.objects.none(),
        method="filter_topic",
        label="Mavzu",
        empty_label="Barcha mavzular",
    )
    difficulty = django_filters.ChoiceFilter(
        choices=Difficulty.choices, label="Qiyinlik", empty_label="Barcha darajalar"
    )
    type = django_filters.ChoiceFilter(
        choices=QuestionType.choices, label="Turi", empty_label="Barcha turlar"
    )

    class Meta:
        model = Question
        fields = ["q", "topic", "difficulty", "type"]

    def __init__(self, *args, course, **kwargs):
        super().__init__(*args, **kwargs)
        self.filters["topic"].queryset = course.topics.all()
        for name, field in self.form.fields.items():
            field.widget.attrs["class"] = "form-control" if name == "q" else "form-select"
        self.form.fields["q"].widget.attrs["placeholder"] = "Savol matni bo'yicha qidirish"

    def filter_search(self, queryset, name, value):
        return queryset.search(value)

    @extend_schema_field(OpenApiTypes.INT)  # topic — GenericForeignKey, Swagger turini bilmaydi
    def filter_topic(self, queryset, name, value):
        return queryset.for_topic(value)
