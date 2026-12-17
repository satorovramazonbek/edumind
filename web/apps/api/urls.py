from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from . import views

app_name = "api"

urlpatterns = [
    path("auth/token/", views.LoginView.as_view(), name="token"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("courses/", views.CourseListCreateView.as_view(), name="courses"),
    path("courses/join/", views.JoinCourseView.as_view(), name="course_join"),
    path(
        "courses/<int:course_pk>/questions/",
        views.QuestionListCreateView.as_view(),
        name="questions",
    ),
    path(
        "courses/<int:course_pk>/questions/import/",
        views.QuestionImportView.as_view(),
        name="question_import",
    ),
    path(
        "courses/<int:course_pk>/questions/import/<int:job_pk>/confirm/",
        views.QuestionImportConfirmView.as_view(),
        name="question_import_confirm",
    ),
    path(
        "courses/<int:course_pk>/questions/export/",
        views.QuestionExportView.as_view(),
        name="question_export",
    ),
    path("courses/<int:course_pk>/quizzes/", views.QuizListCreateView.as_view(), name="quizzes"),
    path("quizzes/<int:pk>/attempts/", views.AttemptStartView.as_view(), name="attempt_start"),
    path("quizzes/<int:pk>/report/", views.QuizReportView.as_view(), name="quiz_report"),
    path("notifications/", views.NotificationListView.as_view(), name="notifications"),
    path("attempts/<int:pk>/answers/", views.AttemptAnswersView.as_view(), name="answers"),
    path("attempts/<int:pk>/submit/", views.AttemptSubmitView.as_view(), name="submit"),
    path("attempts/<int:pk>/result/", views.AttemptResultView.as_view(), name="result"),
]
