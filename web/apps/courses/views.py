from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Count
from django.forms import Form
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    FormView,
    ListView,
    UpdateView,
)

from apps.core.mixins import (
    CourseMemberRequiredMixin,
    CourseOwnerRequiredMixin,
    StudentRequiredMixin,
    TeacherRequiredMixin,
)

from .forms import CourseForm, JoinCourseForm, TopicForm
from .models import Course, Topic


class CourseQuerysetMixin:
    def get_course_queryset(self):
        return Course.objects.select_related("owner")


# ---------- Kurslar ----------


class CourseListView(LoginRequiredMixin, ListView):
    template_name = "courses/course_list.html"
    context_object_name = "courses"
    paginate_by = 12

    def get_queryset(self):
        return (
            Course.objects.for_user(self.request.user)
            .select_related("owner")
            .annotate(
                student_count=Count("students", distinct=True),
                topic_count=Count("topics", distinct=True),
            )
        )


class CourseDetailView(CourseQuerysetMixin, CourseMemberRequiredMixin, DetailView):
    template_name = "courses/course_detail.html"
    context_object_name = "course"

    def get_object(self, queryset=None):
        return self.course

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        user = self.request.user
        ctx["is_owner"] = user.is_superuser or self.course.is_owned_by(user)
        ctx["topics"] = self.course.topics.all()
        if ctx["is_owner"]:
            ctx["students"] = self.course.students.order_by("full_name")
            ctx["topic_form"] = TopicForm(course=self.course)
        return ctx


class CourseCreateView(
    TeacherRequiredMixin, PermissionRequiredMixin, SuccessMessageMixin, CreateView
):
    permission_required = "courses.add_course"
    form_class = CourseForm
    template_name = "courses/course_form.html"
    success_message = "Kurs yaratildi."

    def form_valid(self, form):
        form.instance.owner = self.request.user
        return super().form_valid(form)


class CourseUpdateView(
    CourseQuerysetMixin,
    CourseOwnerRequiredMixin,
    PermissionRequiredMixin,
    SuccessMessageMixin,
    UpdateView,
):
    permission_required = "courses.change_course"
    form_class = CourseForm
    template_name = "courses/course_form.html"
    success_message = "Kurs saqlandi."

    def get_object(self, queryset=None):
        return self.course


class CourseDeleteView(
    CourseQuerysetMixin, CourseOwnerRequiredMixin, PermissionRequiredMixin, DeleteView
):
    permission_required = "courses.delete_course"
    template_name = "courses/course_confirm_delete.html"
    success_url = reverse_lazy("courses:list")

    def get_object(self, queryset=None):
        return self.course

    def form_valid(self, form):
        messages.success(self.request, f"“{self.course.title}” kursi o'chirildi.")
        return super().form_valid(form)


class RegenerateInviteCodeView(CourseQuerysetMixin, CourseOwnerRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        self.course.regenerate_invite_code()
        messages.success(request, f"Yangi taklif kodi: {self.course.invite_code}")
        return redirect(self.course)


class RemoveStudentView(CourseQuerysetMixin, CourseOwnerRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        student = get_object_or_404(self.course.students, pk=kwargs["user_pk"])
        self.course.students.remove(student)
        messages.success(request, f"{student} kursdan chiqarildi.")
        return redirect(self.course)


class JoinCourseView(StudentRequiredMixin, PermissionRequiredMixin, FormView):
    permission_required = "courses.join_course"
    form_class = JoinCourseForm
    template_name = "courses/course_join.html"

    def get_initial(self):
        return {"invite_code": self.request.GET.get("code", "")}

    def form_valid(self, form):
        course = form.course
        if course.enroll(self.request.user):
            messages.success(self.request, f"“{course.title}” kursiga qo'shildingiz.")
        else:
            messages.info(self.request, "Siz bu kursga allaqachon qo'shilgansiz.")
        return redirect(course)


# ---------- Mavzular ----------


class TopicMixin(CourseQuerysetMixin, CourseOwnerRequiredMixin):
    model = Topic
    form_class = TopicForm
    template_name = "courses/topic_form.html"

    def get_queryset(self):
        return self.course.topics.all()

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if issubclass(self.get_form_class(), TopicForm):
            kwargs["course"] = self.course
        return kwargs

    def get_success_url(self):
        return reverse("courses:detail", args=[self.course.pk]) + "#topics"


class TopicCreateView(TopicMixin, PermissionRequiredMixin, SuccessMessageMixin, CreateView):
    permission_required = "courses.add_topic"
    success_message = "Mavzu qo'shildi."

    def form_valid(self, form):
        form.instance.course = self.course
        return super().form_valid(form)


class TopicUpdateView(TopicMixin, PermissionRequiredMixin, SuccessMessageMixin, UpdateView):
    permission_required = "courses.change_topic"
    pk_url_kwarg = "topic_pk"
    success_message = "Mavzu saqlandi."


class TopicDeleteView(TopicMixin, PermissionRequiredMixin, DeleteView):
    permission_required = "courses.delete_topic"
    pk_url_kwarg = "topic_pk"
    form_class = Form  # tasdiqlash uchun bo'sh forma
    template_name = "courses/topic_confirm_delete.html"

    def form_valid(self, form):
        messages.success(self.request, "Mavzu o'chirildi.")
        return super().form_valid(form)
