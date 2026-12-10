from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class ImportJob(TimeStampedModel):
    """Fayldan savollar importi: yuklash -> ko'rib chiqish -> tasdiqlash."""

    class Status(models.TextChoices):
        PREVIEW = "preview", "Ko'rib chiqilmoqda"
        DONE = "done", "Import qilindi"
        CANCELLED = "cancelled", "Bekor qilindi"

    course = models.ForeignKey(
        "courses.Course", on_delete=models.CASCADE, related_name="import_jobs", verbose_name="kurs"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="import_jobs",
        verbose_name="yuklagan",
    )
    file = models.FileField("fayl", upload_to="imports/%Y/%m/")
    original_name = models.CharField("fayl nomi", max_length=255)
    format = models.CharField("format", max_length=16)
    status = models.CharField(
        "holati", max_length=16, choices=Status.choices, default=Status.PREVIEW
    )
    total_rows = models.PositiveIntegerField("jami qatorlar", default=0)
    valid_rows = models.PositiveIntegerField("to'g'ri qatorlar", default=0)
    imported_count = models.PositiveIntegerField("import qilingan savollar", default=0)
    # [{"row": 5, "message": "..."}]
    error_rows = models.JSONField("xato qatorlar", default=list, blank=True)
    new_topics = models.JSONField("yangi mavzular", default=list, blank=True)

    class Meta:
        verbose_name = "import"
        verbose_name_plural = "importlar"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.original_name} ({self.get_status_display()})"

    @property
    def error_count(self) -> int:
        return len(self.error_rows)

    @property
    def is_pending(self) -> bool:
        return self.status == self.Status.PREVIEW
