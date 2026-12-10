import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook

from apps.courses.models import Topic
from quizkit.models import Choice, Question

HEADER = ["type", "text", "topic", "difficulty", "points", "explanation", "A", "B", "C", "correct"]

VALID_ROWS = [
    ["single", "Poytaxt?", "Geografiya", "oson", 1, "", "Samarqand", "Toshkent", "", "B"],
    ["multiple", "Juft sonlar?", "Matematika", "o'rta", 2, "Izoh", "2", "3", "4", "A,C"],
    ["true_false", "Yer yumaloq", "", "", "", "", "", "", "", "to'g'ri"],
    ["short", "2+2*2?", "matematika", "qiyin", 1.5, "", "", "", "", "6|olti"],
]
BROKEN_ROWS = [
    ["single", "", "", "", "", "", "a", "b", "", "A"],
    ["single", "Harf xato", "", "", "", "", "a", "b", "", "D"],
]


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"


def xlsx_bytes(rows):
    wb = Workbook()
    for row in rows:
        wb.active.append(row)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


@pytest.fixture
def make_upload():
    def _make(rows=None, name="savollar.xlsx", content=None):
        if content is None:
            content = xlsx_bytes([HEADER, *(VALID_ROWS if rows is None else rows)])
        return SimpleUploadedFile(name, content)

    return _make


@pytest.fixture
def topic(course):
    return Topic.objects.create(course=course, title="Matematika")


@pytest.fixture
def make_question(course):
    def _make(text="Savol", choices=(("a", True), ("b", False)), **kwargs):
        kwargs.setdefault("owner", course.owner)
        kwargs.setdefault("context", course)
        q = Question.objects.create(text=text, **kwargs)
        for order, (ctext, correct) in enumerate(choices, start=1):
            Choice.objects.create(question=q, text=ctext, is_correct=correct, order=order)
        return q

    return _make
