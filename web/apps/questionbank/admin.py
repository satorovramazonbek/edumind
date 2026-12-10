from django.contrib import admin

from .models import ImportJob


@admin.register(ImportJob)
class ImportJobAdmin(admin.ModelAdmin):
    list_display = ("original_name", "course", "format", "status", "total_rows", "imported_count")
    list_filter = ("status", "format")
    list_select_related = ("course",)
    readonly_fields = ("error_rows", "new_topics")
