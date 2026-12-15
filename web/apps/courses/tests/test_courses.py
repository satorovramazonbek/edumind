import pytest
from django.urls import reverse

from apps.courses.models import Course, Topic

pytestmark = pytest.mark.django_db


class TestCourseModel:
    def test_invite_code_generated_and_unique(self, teacher):
        a = Course.objects.create(owner=teacher, title="A")
        b = Course.objects.create(owner=teacher, title="B")
        assert len(a.invite_code) == Course.INVITE_CODE_LENGTH
        assert a.invite_code != b.invite_code

    def test_regenerate_invite_code(self, course):
        old = course.invite_code
        course.regenerate_invite_code()
        course.refresh_from_db()
        assert course.invite_code and course.invite_code != old

    def test_membership_and_enroll(self, course, teacher, student):
        assert course.is_member(teacher)
        assert not course.is_member(student)
        assert course.enroll(student) is True
        assert course.enroll(student) is False
        assert course.is_member(student)

    def test_for_user_queryset(self, course, teacher, other_teacher, student):
        assert list(Course.objects.for_user(teacher)) == [course]
        assert list(Course.objects.for_user(other_teacher)) == []
        course.enroll(student)
        assert list(Course.objects.for_user(student)) == [course]

    def test_topic_auto_order(self, course):
        t1 = Topic.objects.create(course=course, title="Birinchi")
        t2 = Topic.objects.create(course=course, title="Ikkinchi")
        assert (t1.order, t2.order) == (1, 2)
        assert list(course.topics.all()) == [t1, t2]


class TestCourseCrud:
    def test_teacher_creates_course(self, client, teacher):
        client.force_login(teacher)
        resp = client.post(
            reverse("courses:create"), {"title": "Yangi kurs", "description": "", "is_active": "on"}
        )
        course = Course.objects.get(title="Yangi kurs")
        assert resp.status_code == 302 and resp.url == course.get_absolute_url()
        assert course.owner == teacher

    def test_student_cannot_create_course(self, client, student):
        client.force_login(student)
        assert client.get(reverse("courses:create")).status_code == 403
        client.post(reverse("courses:create"), {"title": "X"})
        assert not Course.objects.exists()

    def test_anonymous_redirected_to_login(self, client, course):
        resp = client.get(course.get_absolute_url())
        assert resp.status_code == 302 and reverse("accounts:login") in resp.url

    def test_owner_updates_course(self, client, teacher, course):
        client.force_login(teacher)
        client.post(reverse("courses:update", args=[course.pk]), {"title": "Yangi nom"})
        course.refresh_from_db()
        assert course.title == "Yangi nom"
        assert course.is_active is False  # belgilanmagan checkbox

    def test_other_teacher_cannot_update_or_delete(self, client, other_teacher, course):
        client.force_login(other_teacher)
        assert (
            client.post(reverse("courses:update", args=[course.pk]), {"title": "X"}).status_code
            == 403
        )
        assert client.post(reverse("courses:delete", args=[course.pk])).status_code == 403
        assert Course.objects.filter(pk=course.pk, title="Algoritmlar").exists()

    def test_owner_deletes_course(self, client, teacher, course):
        client.force_login(teacher)
        resp = client.post(reverse("courses:delete", args=[course.pk]))
        assert resp.status_code == 302
        assert not Course.objects.exists()

    def test_list_shows_only_own_courses(self, client, teacher, other_teacher, course):
        Course.objects.create(owner=other_teacher, title="Begona kurs")
        client.force_login(teacher)
        content = client.get(reverse("courses:list")).content.decode()
        assert "Algoritmlar" in content and "Begona kurs" not in content

    def test_with_counts(self, course, teacher, make_user):
        """Ikki JOIN sanoqlarni ko'paytirib yubormaydi, yangi kurs birinchi turadi."""
        course.students.add(make_user(), make_user())
        for title in ("A", "B", "C"):
            Topic.objects.create(course=course, title=title)
        newer = Course.objects.create(owner=teacher, title="Yangi")
        courses = Course.objects.for_user(teacher).with_counts()
        assert courses.ordered
        assert [(c.pk, c.student_count, c.topic_count) for c in courses] == [
            (newer.pk, 0, 0),
            (course.pk, 2, 3),
        ]

    def test_missing_course_404(self, client, teacher):
        client.force_login(teacher)
        assert client.get(reverse("courses:detail", args=[999])).status_code == 404


class TestAccess:
    def test_student_cannot_see_foreign_course(self, client, student, course):
        client.force_login(student)
        assert client.get(course.get_absolute_url()).status_code == 403

    def test_enrolled_student_sees_course_but_not_invite_code(self, client, student, course):
        course.enroll(student)
        client.force_login(student)
        resp = client.get(course.get_absolute_url())
        assert resp.status_code == 200
        assert course.invite_code not in resp.content.decode()

    def test_owner_sees_invite_code(self, client, teacher, course):
        client.force_login(teacher)
        assert course.invite_code in client.get(course.get_absolute_url()).content.decode()


class TestJoin:
    def test_student_joins_with_code(self, client, student, course):
        client.force_login(student)
        resp = client.post(reverse("courses:join"), {"invite_code": course.invite_code.lower()})
        assert resp.status_code == 302 and resp.url == course.get_absolute_url()
        assert course.students.filter(pk=student.pk).exists()

    def test_join_twice_is_harmless(self, client, student, course):
        client.force_login(student)
        client.post(reverse("courses:join"), {"invite_code": course.invite_code})
        client.post(reverse("courses:join"), {"invite_code": course.invite_code})
        assert course.students.count() == 1

    def test_wrong_code(self, client, student, course):
        client.force_login(student)
        resp = client.post(reverse("courses:join"), {"invite_code": "NOPE1234"})
        assert resp.status_code == 200 and "topilmadi" in resp.content.decode()
        assert course.students.count() == 0

    def test_inactive_course_cannot_be_joined(self, client, student, course):
        course.is_active = False
        course.save()
        client.force_login(student)
        resp = client.post(reverse("courses:join"), {"invite_code": course.invite_code})
        assert resp.status_code == 200
        assert course.students.count() == 0

    def test_teacher_cannot_use_join(self, client, teacher):
        client.force_login(teacher)
        assert client.get(reverse("courses:join")).status_code == 403

    def test_join_prefills_code_from_query(self, client, student):
        client.force_login(student)
        resp = client.get(reverse("courses:join") + "?code=ABC")
        assert 'value="ABC"' in resp.content.decode()

    def test_owner_regenerates_code_and_removes_student(self, client, teacher, student, course):
        course.enroll(student)
        old = course.invite_code
        client.force_login(teacher)
        client.post(reverse("courses:regenerate_code", args=[course.pk]))
        client.post(reverse("courses:remove_student", args=[course.pk, student.pk]))
        course.refresh_from_db()
        assert course.invite_code != old
        assert course.students.count() == 0

    def test_student_cannot_regenerate_code(self, client, student, course):
        course.enroll(student)
        client.force_login(student)
        assert client.post(reverse("courses:regenerate_code", args=[course.pk])).status_code == 403


class TestTopics:
    def test_owner_crud_topic(self, client, teacher, course):
        client.force_login(teacher)
        client.post(reverse("courses:topic_create", args=[course.pk]), {"title": "Saralash"})
        topic = course.topics.get()
        assert topic.order == 1

        client.post(
            reverse("courses:topic_update", args=[course.pk, topic.pk]),
            {"title": "Saralash algoritmlari", "order": 5},
        )
        topic.refresh_from_db()
        assert (topic.title, topic.order) == ("Saralash algoritmlari", 5)

        client.post(reverse("courses:topic_delete", args=[course.pk, topic.pk]))
        assert not course.topics.exists()

    def test_duplicate_topic_title_rejected(self, client, teacher, course):
        Topic.objects.create(course=course, title="Graflar")
        client.force_login(teacher)
        resp = client.post(reverse("courses:topic_create", args=[course.pk]), {"title": "graflar"})
        assert resp.status_code == 200
        assert course.topics.count() == 1

    def test_student_cannot_add_topic(self, client, student, course):
        course.enroll(student)
        client.force_login(student)
        resp = client.post(reverse("courses:topic_create", args=[course.pk]), {"title": "X"})
        assert resp.status_code == 403

    def test_topic_of_other_course_404(self, client, teacher, other_teacher, course):
        foreign = Course.objects.create(owner=other_teacher, title="F")
        topic = Topic.objects.create(course=foreign, title="T")
        client.force_login(teacher)
        url = reverse("courses:topic_update", args=[course.pk, topic.pk])
        assert client.get(url).status_code == 404
