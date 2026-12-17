from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import ListView

from . import services
from .models import Notification


class NotificationListView(LoginRequiredMixin, ListView):
    template_name = "notifications/list.html"
    context_object_name = "notifications"
    paginate_by = 20

    def get_queryset(self):
        return Notification.objects.inbox(self.request.user)


class OpenNotificationView(LoginRequiredMixin, View):
    """Xabarni o'qilgan deb belgilab, u haqidagi sahifaga o'tkazadi."""

    http_method_names = ["post"]

    def post(self, request, pk):
        notification = get_object_or_404(Notification.objects.inbox(request.user), pk=pk)
        if not notification.is_read:
            notification.is_read = True
            notification.save(update_fields=["is_read", "updated_at"])
        return redirect(notification.url or "notifications:list")


class MarkAllReadView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request):
        services.mark_all_read(request.user)
        return redirect("notifications:list")
