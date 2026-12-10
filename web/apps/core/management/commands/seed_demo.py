from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import Role, User
from apps.courses.models import Course

DEMO_PASSWORD = "demo12345"

USERS = [
    ("admin@edumind.uz", "Administrator", Role.ADMIN),
    ("teacher@edumind.uz", "Aziza Karimova", Role.TEACHER),
    ("student1@edumind.uz", "Bobur Aliyev", Role.STUDENT),
    ("student2@edumind.uz", "Dilnoza Rahimova", Role.STUDENT),
]

COURSE = {
    "title": "Python dasturlash asoslari",
    "description": "O'zgaruvchilar, shartlar, sikllar va funksiyalar.",
    "topics": ["O'zgaruvchilar va turlar", "Shart operatorlari", "Sikllar", "Funksiyalar"],
}


class Command(BaseCommand):
    help = "Demo foydalanuvchilar va kurs yaratadi (parol: demo12345)"

    @transaction.atomic
    def handle(self, *args, **options):
        users = {}
        for email, name, role in USERS:
            user, created = User.objects.get_or_create(
                email=email,
                defaults={
                    "full_name": name,
                    "role": role,
                    "is_staff": role == Role.ADMIN,
                    "is_superuser": role == Role.ADMIN,
                },
            )
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save()
            users[role] = users.get(role, []) + [user]
            self.stdout.write(f"{'+' if created else '='} {email} ({role.label})")

        teacher = users[Role.TEACHER][0]
        course, created = Course.objects.get_or_create(
            title=COURSE["title"],
            owner=teacher,
            defaults={"description": COURSE["description"]},
        )
        for title in COURSE["topics"]:
            course.topics.get_or_create(title=title)
        course.students.add(*users[Role.STUDENT])

        self.stdout.write(
            self.style.SUCCESS(
                f"Tayyor. Kurs: “{course.title}”, taklif kodi: {course.invite_code}. "
                f"Barcha demo parollar: {DEMO_PASSWORD}"
            )
        )
