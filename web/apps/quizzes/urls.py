from django.urls import path

from . import views

app_name = "quizzes"

urlpatterns = [
    path("", views.QuizListView.as_view(), name="list"),
    path("new/", views.QuizCreateView.as_view(), name="create"),
    path("<int:quiz_pk>/", views.QuizDetailView.as_view(), name="detail"),
    path("<int:quiz_pk>/edit/", views.QuizUpdateView.as_view(), name="update"),
    path("<int:quiz_pk>/delete/", views.QuizDeleteView.as_view(), name="delete"),
    path("<int:quiz_pk>/questions/", views.QuizQuestionsView.as_view(), name="questions"),
    path("<int:quiz_pk>/rules/", views.RuleCreateView.as_view(), name="rule_create"),
    path(
        "<int:quiz_pk>/rules/<int:rule_pk>/delete/",
        views.RuleDeleteView.as_view(),
        name="rule_delete",
    ),
    path("<int:quiz_pk>/publish/", views.PublishView.as_view(), name="publish"),
    path("<int:quiz_pk>/preview/", views.QuizPreviewView.as_view(), name="preview"),
]
