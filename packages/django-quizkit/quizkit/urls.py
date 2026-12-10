from django.urls import path

from . import views

app_name = "quizkit"

urlpatterns = [
    path("", views.QuizListView.as_view(), name="quiz_list"),
    path("<int:pk>/", views.QuizDetailView.as_view(), name="quiz_detail"),
]
