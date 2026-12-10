from django.contrib import admin

from quizkit.models import Question


def test_question_admin_registered():
    model_admin = admin.site._registry[Question]
    assert model_admin.inlines[0].model.__name__ == "Choice"
