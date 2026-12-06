from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.http import HttpResponse, JsonResponse
from django.contrib import messages
from django.utils import timezone
from core.models import CustomUser, Lecture, ReputationLog, UserBadge, LectureVote, UserNotification, AdminAuditLog
from core.services.nickname_validator import validate_nickname


@login_required
def my_profile_view(request):
    return profile_view(request, request.user.id)


@login_required
def profile_view(request, user_id):
    profile_user = get_object_or_404(CustomUser, pk=user_id)
    my_lectures = (
        Lecture.objects.filter(author=profile_user)
        .select_related('subject', 'moderated_by')
        .prefetch_related('photos')
        .order_by('-created_at')
    )
    rp_history = []
    if profile_user == request.user:
        rp_history = ReputationLog.objects.filter(user=profile_user).order_by('-created_at')[:30]
    badges = UserBadge.objects.filter(user=profile_user).select_related('badge')
    bookmarks = []
    if profile_user == request.user:
        bookmarks = (
            LectureVote.objects.filter(user=profile_user, is_bookmarked=True)
            .select_related('lecture', 'lecture__subject', 'lecture__author')
            .prefetch_related('lecture__photos')
        )

    return render(request, 'profile/index.html', {
        'profile_user': profile_user,
        'my_lectures': my_lectures,
        'rp_history': rp_history,
        'badges': badges,
        'bookmarks': bookmarks,
        'is_own_profile': profile_user == request.user,
    })


@login_required
def certificate_view(request):
    user = request.user
    if user.reputation_points < 500 and not (user.is_admin_role or user.is_staff):
        return HttpResponse('Официальный сертификат доступен для авторов со статусом Легенда кафедры и Магистр Знаний.', status=403)
    import uuid
    cert_code = f"UNI-CERT-{user.id:04d}-{str(uuid.uuid4())[:8].upper()}"
    return render(request, 'profile/certificate.html', {
        'student': user,
        'cert_code': cert_code,
        'issue_date': timezone.now().strftime('%d.%m.%Y'),
    })


@login_required
@require_POST
def change_nickname_view(request):
    user = request.user
    new_nick = (request.POST.get('new_nickname') or request.POST.get('nickname') or '').strip()
    
    is_valid, error = validate_nickname(new_nick, current_user=user)
    if not is_valid:
        messages.error(request, error)
        return redirect(request.META.get('HTTP_REFERER', 'index'))
    
    old_nick = user.username
    user.username = new_nick
    user.must_change_nickname = False
    user.nickname_warning_text = ''
    user.save(update_fields=['username', 'must_change_nickname', 'nickname_warning_text'])

    AdminAuditLog.objects.create(
        admin_user=user,
        action='Пользователь обновил имя',
        target_user=user,
        details=f'Было: {old_nick}, стало: {new_nick}'
    )

    UserNotification.objects.create(
        user=user,
        title='Имя пользователя обновлено',
        message=f'Ваше имя успешно изменено на {new_nick}.',
        notification_type=UserNotification.TYPE_SUCCESS
    )

    messages.success(request, f'Имя пользователя успешно изменено на {new_nick}!')
    return redirect(request.META.get('HTTP_REFERER', 'index'))


@login_required
@require_POST
def mark_notifications_read_view(request):
    user = request.user
    UserNotification.objects.filter(user=user, is_read=False).update(is_read=True)
    if request.headers.get('HX-Request'):
        return HttpResponse('')
    return redirect(request.META.get('HTTP_REFERER', 'index'))
