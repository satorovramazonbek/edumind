from django.contrib import admin

from quizkit.models import Choice, Question


class ChoiceInline(admin.TabularInline):
    model = Choice
    extra = 0
    fields = ("order", "text", "is_correct")


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("__str__", "type", "difficulty", "points", "owner", "created_at")
    list_filter = ("type", "difficulty")
    search_fields = ("text",)
    list_select_related = ("owner",)
    raw_id_fields = ("owner",)
    inlines = [ChoiceInline]
