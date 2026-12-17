from .services import unread_count


def unread_notifications(request):
    """Navbar uchun. Funksiya beriladi: so'rov faqat shablon uni ishlatganda bajariladi."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    return {"unread_notifications": lambda: unread_count(user)}
