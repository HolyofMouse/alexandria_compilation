from core.models import Lecture, CustomUser, UserNotification


def platform_context(request):
    """Context processor providing notifications, pending moderation count, and user status."""
    context = {
        'pending_moderation_count': 0,
        'unread_notifications_count': 0,
        'user_notifications': [],
    }
    user = getattr(request, 'user', None)
    if user and user.is_authenticated:
        if user.is_admin_role or user.is_staff:
            context['pending_moderation_count'] = Lecture.objects.filter(status=Lecture.STATUS_PENDING).count()

        notifs = UserNotification.objects.filter(user=user).order_by('-created_at')
        context['unread_notifications_count'] = notifs.filter(is_read=False).count()
        context['user_notifications'] = notifs[:6]

    return context
