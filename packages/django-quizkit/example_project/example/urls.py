from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("", RedirectView.as_view(url="/quiz/")),
    path("admin/", admin.site.urls),
    path("quiz/", include("quizkit.urls")),
]
