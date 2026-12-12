from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="courses:list", permanent=False), name="home"),
    path("admin/", admin.site.urls),
    path("accounts/", include("apps.accounts.urls")),
    path("courses/", include("apps.courses.urls")),
    path("courses/<int:course_pk>/questions/", include("apps.questionbank.urls")),
    path("courses/<int:course_pk>/quizzes/", include("apps.quizzes.urls")),
    path("", include("apps.assessment.urls")),
    path("", include("apps.reports.urls")),
]
