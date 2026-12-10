from django.contrib import admin

from quizkit.models import Answer, Attempt, Choice, Question, Quiz, QuizQuestion, QuizRule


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


class QuizQuestionInline(admin.TabularInline):
    model = QuizQuestion
    extra = 0
    raw_id_fields = ("question",)


class QuizRuleInline(admin.TabularInline):
    model = QuizRule
    extra = 0


@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "scoring", "selection_mode", "is_published", "opens_at")
    list_filter = ("is_published", "scoring", "selection_mode")
    search_fields = ("title",)
    raw_id_fields = ("owner",)
    inlines = [QuizQuestionInline, QuizRuleInline]


class AnswerInline(admin.TabularInline):
    model = Answer
    extra = 0
    fields = ("question", "text_answer", "score", "manual_override")
    readonly_fields = ("question", "text_answer", "score")


@admin.register(Attempt)
class AttemptAdmin(admin.ModelAdmin):
    list_display = ("quiz", "user", "status", "score", "max_score", "started_at")
    list_filter = ("status",)
    list_select_related = ("quiz", "user")
    inlines = [AnswerInline]
