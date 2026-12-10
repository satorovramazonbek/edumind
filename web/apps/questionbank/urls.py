from django.urls import path

from . import views

app_name = "questionbank"

# config/urls.py: courses/<int:course_pk>/questions/
urlpatterns = [
    path("", views.QuestionListView.as_view(), name="list"),
    path("new/", views.QuestionCreateView.as_view(), name="create"),
    path("<int:pk>/edit/", views.QuestionUpdateView.as_view(), name="update"),
    path("<int:pk>/delete/", views.QuestionDeleteView.as_view(), name="delete"),
    path("import/", views.ImportView.as_view(), name="import"),
    path("import/<int:job_pk>/", views.ImportPreviewView.as_view(), name="import_preview"),
    path("export/", views.ExportView.as_view(), name="export"),
    path("sample/", views.SampleFileView.as_view(), name="sample"),
]
