"""View'lar uchun qayta ishlatiladigan ruxsat mixinlari.

Mixinlar kurs modelini import qilmaydi: subklass ``get_course()`` ni beradi,
kurs obyekti esa ``is_member(user)`` va ``is_owned_by(user)`` metodlariga ega
bo'lishi kifoya (duck typing). Shu sababli ``core`` boshqa ilovalarga bog'liq emas.
"""

from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.utils.functional import cached_property


class TeacherRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Faqat o'qituvchi (yoki administrator) kira oladi."""

    def test_func(self) -> bool:
        return getattr(self.request.user, "is_teacher", False)


class StudentRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Faqat talaba kira oladi."""

    def test_func(self) -> bool:
        return getattr(self.request.user, "is_student", False)


class CourseMixin:
    """``self.course`` ni URL'dagi ``course_pk`` (yoki ``pk``) dan oladi."""

    course_url_kwarg = "course_pk"

    def get_course_queryset(self):
        raise NotImplementedError("get_course_queryset() ni aniqlang")

    @cached_property
    def course(self):
        from django.shortcuts import get_object_or_404

        pk = self.kwargs.get(self.course_url_kwarg) or self.kwargs.get("pk")
        return get_object_or_404(self.get_course_queryset(), pk=pk)

    def get_context_data(self, **kwargs):
        kwargs.setdefault("course", self.course)
        return super().get_context_data(**kwargs)


class CourseMemberRequiredMixin(LoginRequiredMixin, UserPassesTestMixin, CourseMixin):
    """Kurs egasi, kurs talabasi yoki administrator kira oladi."""

    def test_func(self) -> bool:
        user = self.request.user
        return user.is_superuser or self.course.is_member(user)


class CourseOwnerRequiredMixin(LoginRequiredMixin, UserPassesTestMixin, CourseMixin):
    """Faqat kurs egasi (o'qituvchi) yoki administrator kira oladi."""

    def test_func(self) -> bool:
        user = self.request.user
        return user.is_superuser or self.course.is_owned_by(user)
