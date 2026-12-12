from django.urls import path

from . import views

app_name = "assessment"

urlpatterns = [
    path(
        "courses/<int:course_pk>/quizzes/<int:quiz_pk>/start/",
        views.StartAttemptView.as_view(),
        name="start",
    ),
    path(
        "courses/<int:course_pk>/quizzes/<int:quiz_pk>/attempts/",
        views.QuizAttemptsView.as_view(),
        name="quiz_attempts",
    ),
    path("attempts/<int:pk>/", views.TakeAttemptView.as_view(), name="take"),
    path("attempts/<int:pk>/autosave/", views.AutosaveView.as_view(), name="autosave"),
    path("attempts/<int:pk>/submit/", views.SubmitAttemptView.as_view(), name="submit"),
    path("attempts/<int:pk>/result/", views.AttemptResultView.as_view(), name="result"),
    path(
        "attempts/<int:pk>/answers/<int:answer_pk>/score/",
        views.ManualScoreView.as_view(),
        name="manual_score",
    ),
]
