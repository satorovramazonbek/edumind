"""API ruxsatlari: model darajasi (Django Permission) va obyekt darajasi (kurs, urinish).

Klasslar ``view.course`` / ``view.attempt`` obyektlaridan foydalanadi (``views.py`` mixinlari).
``permission_classes`` da ``IsAuthenticated`` har doim birinchi turadi.
"""

from rest_framework.permissions import SAFE_METHODS, BasePermission


class HasModelPermissions(BasePermission):
    """View'dagi ``required_permissions = {"GET": [...], "POST": [...]}`` ni tekshiradi."""

    def has_permission(self, request, view) -> bool:
        return request.user.has_perms(view.required_permissions.get(request.method, []))


def is_course_owner(user, course) -> bool:
    return user.is_superuser or bool(course and course.is_owned_by(user))


class IsCourseOwner(BasePermission):
    message = "Bu amal faqat kurs egasi uchun."

    def has_permission(self, request, view) -> bool:
        return is_course_owner(request.user, view.course)


class IsCourseMember(BasePermission):
    message = "Siz bu kurs a'zosi emassiz."

    def has_permission(self, request, view) -> bool:
        course, user = view.course, request.user
        return user.is_superuser or bool(course and course.is_member(user))


class IsCourseOwnerOrReadOnlyMember(BasePermission):
    """O'qish — kurs a'zolariga, yozish — faqat kurs egasiga."""

    def has_permission(self, request, view) -> bool:
        rule = IsCourseMember if request.method in SAFE_METHODS else IsCourseOwner
        return rule().has_permission(request, view)


class IsAttemptOwner(BasePermission):
    """Talaba faqat o'z urinishi bilan ishlaydi va hali kurs a'zosi bo'lishi kerak."""

    message = "Bu urinish sizga tegishli emas."

    def has_permission(self, request, view) -> bool:
        return view.attempt.user_id == request.user.pk and bool(
            view.course and view.course.is_member(request.user)
        )


class IsAttemptOwnerOrCourseOwner(IsAttemptOwner):
    def has_permission(self, request, view) -> bool:
        return is_course_owner(request.user, view.course) or super().has_permission(request, view)
