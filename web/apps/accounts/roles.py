"""Rollar va ularning Django Group/Permission'lari.

Har bir rol bitta ``Group`` ga mos keladi. Foydalanuvchi saqlanganda u
o'z roli guruhiga avtomatik qo'shiladi (``signals.py``). Ruxsatlar ro'yxati
shu yerda saqlanadi, yangi ilova qo'shilganda faqat shu lug'at kengaytiriladi.
"""

from django.contrib.auth.models import Group, Permission

from .models import Role

GROUP_NAMES = {
    Role.ADMIN: "Administrator",
    Role.TEACHER: "O'qituvchi",
    Role.STUDENT: "Talaba",
}

QUIZKIT_MANAGE = [
    f"quizkit.{action}_{model}"
    for model in ("quiz", "quizrule", "question", "choice")
    for action in ("view", "add", "change", "delete")
]

# Natijalarni ko'rish va qisqa javobga qo'lda ball qo'yish
QUIZKIT_GRADE = ["quizkit.view_attempt", "quizkit.view_answer", "quizkit.change_answer"]

# "app_label.codename" ko'rinishida
ROLE_PERMISSIONS: dict[str, list[str]] = {
    Role.ADMIN: [
        "accounts.view_user",
        "accounts.change_user",
        "courses.view_course",
        "courses.add_course",
        "courses.change_course",
        "courses.delete_course",
        "courses.view_topic",
        "courses.add_topic",
        "courses.change_topic",
        "courses.delete_topic",
        *QUIZKIT_MANAGE,
        *QUIZKIT_GRADE,
        "questionbank.view_importjob",
        "questionbank.add_importjob",
    ],
    Role.TEACHER: [
        "courses.view_course",
        "courses.add_course",
        "courses.change_course",
        "courses.delete_course",
        "courses.view_topic",
        "courses.add_topic",
        "courses.change_topic",
        "courses.delete_topic",
        *QUIZKIT_MANAGE,
        *QUIZKIT_GRADE,
        "questionbank.view_importjob",
        "questionbank.add_importjob",
    ],
    Role.STUDENT: [
        "courses.view_course",
        "courses.view_topic",
        "courses.join_course",
        "quizkit.view_quiz",
        "quizkit.add_attempt",
        "quizkit.view_attempt",
    ],
}


def _get_permissions(names: list[str]) -> list[Permission]:
    perms = []
    for name in names:
        app_label, codename = name.split(".")
        perm = Permission.objects.filter(
            content_type__app_label=app_label, codename=codename
        ).first()
        if perm:
            perms.append(perm)
    return perms


def ensure_role_groups() -> None:
    """Rol guruhlarini yaratadi va ruxsatlarini yangilaydi (idempotent)."""
    for role, group_name in GROUP_NAMES.items():
        group, _ = Group.objects.get_or_create(name=group_name)
        group.permissions.set(_get_permissions(ROLE_PERMISSIONS[role]))


def sync_user_group(user) -> None:
    """Foydalanuvchini faqat o'z roli guruhida qoldiradi."""
    role_groups = Group.objects.filter(name__in=GROUP_NAMES.values())
    user.groups.remove(*role_groups)
    group, _ = Group.objects.get_or_create(name=GROUP_NAMES[user.role])
    if not group.permissions.exists():
        group.permissions.set(_get_permissions(ROLE_PERMISSIONS[user.role]))
    user.groups.add(group)
