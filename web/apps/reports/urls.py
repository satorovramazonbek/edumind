from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    path("courses/<int:course_pk>/reports/", views.CourseReportView.as_view(), name="course"),
    path(
        "courses/<int:course_pk>/quizzes/<int:quiz_pk>/report/",
        views.QuizReportView.as_view(),
        name="quiz",
    ),
    path(
        "courses/<int:course_pk>/quizzes/<int:quiz_pk>/report/export/",
        views.QuizReportExportView.as_view(),
        name="export",
    ),
]
