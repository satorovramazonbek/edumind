from django.urls import include, path

urlpatterns = [path("quiz/", include("quizkit.urls"))]
