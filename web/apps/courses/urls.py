from django.urls import path

from . import views

app_name = "courses"

urlpatterns = [
    path("", views.CourseListView.as_view(), name="list"),
    path("new/", views.CourseCreateView.as_view(), name="create"),
    path("join/", views.JoinCourseView.as_view(), name="join"),
    path("<int:pk>/", views.CourseDetailView.as_view(), name="detail"),
    path("<int:pk>/edit/", views.CourseUpdateView.as_view(), name="update"),
    path("<int:pk>/delete/", views.CourseDeleteView.as_view(), name="delete"),
    path(
        "<int:pk>/invite-code/",
        views.RegenerateInviteCodeView.as_view(),
        name="regenerate_code",
    ),
    path(
        "<int:pk>/students/<int:user_pk>/remove/",
        views.RemoveStudentView.as_view(),
        name="remove_student",
    ),
    path("<int:course_pk>/topics/new/", views.TopicCreateView.as_view(), name="topic_create"),
    path(
        "<int:course_pk>/topics/<int:topic_pk>/edit/",
        views.TopicUpdateView.as_view(),
        name="topic_update",
    ),
    path(
        "<int:course_pk>/topics/<int:topic_pk>/delete/",
        views.TopicDeleteView.as_view(),
        name="topic_delete",
    ),
]
