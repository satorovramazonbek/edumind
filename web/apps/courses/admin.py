from django.contrib import admin

from .models import Course, Topic


class TopicInline(admin.TabularInline):
    model = Topic
    extra = 0


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ["title", "owner", "invite_code", "is_active", "created_at"]
    list_filter = ["is_active"]
    search_fields = ["title", "invite_code", "owner__email"]
    readonly_fields = ["invite_code"]
    filter_horizontal = ["students"]
    inlines = [TopicInline]


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ["title", "course", "order"]
    list_filter = ["course"]
    search_fields = ["title"]
