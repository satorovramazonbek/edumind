import pytest
from django.contrib.auth.models import Group
from django.core import mail
from django.urls import reverse

from apps.accounts.models import Role, User
from apps.accounts.roles import GROUP_NAMES

pytestmark = pytest.mark.django_db


class TestUserModel:
    def test_create_user_normalizes_email(self):
        u = User.objects.create_user("Ali@Example.COM", "x", full_name="Ali Valiyev")
        assert u.email == "ali@example.com"
        assert u.role == Role.STUDENT
        assert u.get_short_name() == "Ali"
        assert str(u) == "Ali Valiyev"

    def test_create_user_requires_email(self):
        with pytest.raises(ValueError):
            User.objects.create_user("", "x", full_name="X")

    def test_superuser_is_admin(self):
        u = User.objects.create_superuser("a@a.uz", "x", full_name="Admin")
        assert u.role == Role.ADMIN and u.is_admin and u.is_teacher and not u.is_student

    def test_role_properties(self, teacher, student):
        assert teacher.is_teacher and not teacher.is_student
        assert student.is_student and not student.is_teacher


class TestRoleGroups:
    def test_user_added_to_role_group(self, teacher, student):
        assert list(teacher.groups.values_list("name", flat=True)) == [GROUP_NAMES[Role.TEACHER]]
        assert list(student.groups.values_list("name", flat=True)) == [GROUP_NAMES[Role.STUDENT]]

    def test_permissions_come_from_group(self, teacher, student):
        assert teacher.has_perm("courses.add_course")
        assert not student.has_perm("courses.add_course")
        assert student.has_perm("courses.join_course")

    def test_role_change_moves_group(self, student):
        student.role = Role.TEACHER
        student.save()
        student = User.objects.get(pk=student.pk)  # ruxsatlar keshini tozalash
        assert list(student.groups.values_list("name", flat=True)) == [GROUP_NAMES[Role.TEACHER]]
        assert student.has_perm("courses.add_course")

    def test_groups_exist_after_migrate(self):
        assert set(Group.objects.values_list("name", flat=True)) >= set(GROUP_NAMES.values())


class TestAuthViews:
    def test_register_student_and_login(self, client):
        resp = client.post(
            reverse("accounts:register"),
            {
                "full_name": "Yangi Talaba",
                "email": "new@test.uz",
                "role": Role.STUDENT,
                "password1": "Kuchli-parol-123",
                "password2": "Kuchli-parol-123",
            },
        )
        assert resp.status_code == 302
        user = User.objects.get(email="new@test.uz")
        assert user.role == Role.STUDENT
        assert int(client.session["_auth_user_id"]) == user.pk

    def test_register_cannot_choose_admin(self, client):
        resp = client.post(
            reverse("accounts:register"),
            {
                "full_name": "Hacker",
                "email": "h@test.uz",
                "role": Role.ADMIN,
                "password1": "Kuchli-parol-123",
                "password2": "Kuchli-parol-123",
            },
        )
        assert resp.status_code == 200
        assert not User.objects.filter(email="h@test.uz").exists()

    def test_register_duplicate_email(self, client, student):
        resp = client.post(
            reverse("accounts:register"),
            {
                "full_name": "X",
                "email": student.email.upper(),
                "role": Role.STUDENT,
                "password1": "Kuchli-parol-123",
                "password2": "Kuchli-parol-123",
            },
        )
        assert resp.status_code == 200
        assert "allaqachon" in resp.content.decode()

    def test_login_and_logout(self, client, student):
        resp = client.post(
            reverse("accounts:login"), {"username": student.email, "password": "pass12345!"}
        )
        assert resp.status_code == 302 and resp.url == reverse("courses:list")
        resp = client.post(reverse("accounts:logout"))
        assert resp.status_code == 302
        assert "_auth_user_id" not in client.session

    def test_login_wrong_password(self, client, student):
        resp = client.post(
            reverse("accounts:login"), {"username": student.email, "password": "wrong"}
        )
        assert resp.status_code == 200
        assert "_auth_user_id" not in client.session

    def test_authenticated_user_redirected_from_register(self, client, student):
        client.force_login(student)
        assert client.get(reverse("accounts:register")).status_code == 302

    def test_profile_update(self, client, student):
        client.force_login(student)
        client.post(reverse("accounts:profile"), {"full_name": "Yangilangan Ism"})
        student.refresh_from_db()
        assert student.full_name == "Yangilangan Ism"

    def test_password_reset_sends_email(self, client, student):
        resp = client.post(reverse("accounts:password_reset"), {"email": student.email})
        assert resp.status_code == 302
        assert len(mail.outbox) == 1
        assert "/accounts/reset/" in mail.outbox[0].body
