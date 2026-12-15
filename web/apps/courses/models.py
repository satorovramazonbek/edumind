from django.conf import settings
from django.contrib.contenttypes.fields import GenericRelation
from django.db import IntegrityError, models, transaction
from django.urls import reverse

from apps.core.models import OwnedModel, TimeStampedModel
from apps.core.utils import generate_code


class CourseQuerySet(models.QuerySet):
    def for_user(self, user):
        """Foydalanuvchi ko'ra oladigan kurslar."""
        if not user.is_authenticated:
            return self.none()
        if user.is_superuser:
            return self
        return self.filter(models.Q(owner=user) | models.Q(students=user)).distinct()

    def owned_by(self, user):
        if user.is_superuser:
            return self
        return self.filter(owner=user)

    def with_counts(self):
        """Ro'yxat uchun: egasi, talabalar va mavzular soni (N+1 so'rovsiz)."""
        return (
            self.select_related("owner")
            .annotate(
                student_count=models.Count("students", distinct=True),
                topic_count=models.Count("topics", distinct=True),
            )
            # Guruhlash Meta.ordering ni bekor qiladi, sahifalash uchun tartib aniq bo'lishi kerak
            .order_by("-created_at", "-id")
        )


class Course(OwnedModel):
    INVITE_CODE_LENGTH = 8

    title = models.CharField("nomi", max_length=200)
    description = models.TextField("tavsif", blank=True)
    invite_code = models.CharField("taklif kodi", max_length=16, unique=True, editable=False)
    is_active = models.BooleanField("faol", default=True)
    students = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="enrolled_courses",
        blank=True,
        verbose_name="talabalar",
    )
    # quizkit savollari kursga GenericForeignKey (context) orqali bog'lanadi;
    # bu bog'lanish kurs o'chirilganda uning savollarini ham o'chiradi
    questions = GenericRelation(
        "quizkit.Question", content_type_field="context_ct", object_id_field="context_id"
    )

    objects = CourseQuerySet.as_manager()

    class Meta:
        verbose_name = "kurs"
        verbose_name_plural = "kurslar"
        ordering = ["-created_at"]
        permissions = [("join_course", "Taklif kodi orqali kursga qo'shilish")]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("courses:detail", args=[self.pk])

    def save(self, *args, **kwargs):
        if self.invite_code:
            return super().save(*args, **kwargs)
        # Juda kam ehtimolli to'qnashuvda qayta urinib ko'riladi
        for _ in range(10):
            self.invite_code = generate_code(self.INVITE_CODE_LENGTH)
            try:
                with transaction.atomic():
                    return super().save(*args, **kwargs)
            except IntegrityError:
                if not Course.objects.filter(invite_code=self.invite_code).exists():
                    raise
        raise RuntimeError("Noyob taklif kodi yaratib bo'lmadi")

    def regenerate_invite_code(self):
        self.invite_code = ""
        self.save()

    def is_member(self, user) -> bool:
        if not user.is_authenticated:
            return False
        return self.owner_id == user.pk or self.students.filter(pk=user.pk).exists()

    def enroll(self, user) -> bool:
        """Talabani kursga qo'shadi. Yangi qo'shilgan bo'lsa True."""
        if self.students.filter(pk=user.pk).exists():
            return False
        self.students.add(user)
        return True


class Topic(TimeStampedModel):
    course = models.ForeignKey(
        Course, on_delete=models.CASCADE, related_name="topics", verbose_name="kurs"
    )
    title = models.CharField("nomi", max_length=200)
    order = models.PositiveIntegerField("tartib raqami", default=0)

    class Meta:
        verbose_name = "mavzu"
        verbose_name_plural = "mavzular"
        ordering = ["order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["course", "title"], name="unique_topic_per_course"),
        ]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.pk and not self.order:
            last = self.course.topics.aggregate(m=models.Max("order"))["m"] or 0
            self.order = last + 1
        super().save(*args, **kwargs)
