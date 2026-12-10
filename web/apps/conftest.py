import pytest

from apps.accounts.models import Role, User
from apps.courses.models import Course


@pytest.fixture
def make_user(db):
    counter = {"n": 0}

    def _make(role=Role.STUDENT, **extra):
        counter["n"] += 1
        n = counter["n"]
        return User.objects.create_user(
            email=extra.pop("email", f"user{n}@test.uz"),
            password=extra.pop("password", "pass12345!"),
            full_name=extra.pop("full_name", f"User {n}"),
            role=role,
            **extra,
        )

    return _make


@pytest.fixture
def teacher(make_user):
    return make_user(Role.TEACHER, full_name="Ustoz")


@pytest.fixture
def other_teacher(make_user):
    return make_user(Role.TEACHER, full_name="Boshqa ustoz")


@pytest.fixture
def student(make_user):
    return make_user(Role.STUDENT, full_name="Talaba")


@pytest.fixture
def course(teacher):
    return Course.objects.create(owner=teacher, title="Algoritmlar")
