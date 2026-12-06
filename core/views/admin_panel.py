from django.shortcuts import render, get_object_or_404, redirect
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.db import transaction
from django.http import HttpResponse, HttpResponseForbidden
from django.core.paginator import Paginator
from functools import wraps
import csv
import secrets
import string
from core.models import (
    CustomUser, InviteCode, AdminAuditLog, LectureBounty, Subject, Lecture,
    UserNotification, PlatformSetting
)
from core.services.reputation import add_reputation
from core.services.access import check_and_update_access


def admin_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')
        if not (request.user.is_admin_role or request.user.is_staff):
            from core.views.errors import custom_403
            return custom_403(request)
        return view_func(request, *args, **kwargs)
    return wrapper


@admin_required
def admin_dashboard_view(request):
    total_students = CustomUser.objects.filter(role=CustomUser.ROLE_STUDENT).count()
    total_lectures = Lecture.objects.filter(status=Lecture.STATUS_PUBLISHED).count()
    pending_lectures = Lecture.objects.filter(status=Lecture.STATUS_PENDING).count()
    total_codes = InviteCode.objects.count()
    used_codes = InviteCode.objects.filter(is_used=True).count()
    recent_actions = AdminAuditLog.objects.select_related('admin_user', 'target_user').order_by('-created_at')[:10]
    return render(request, 'admin_panel/dashboard.html', {
        'total_students': total_students,
        'total_lectures': total_lectures,
        'pending_lectures': pending_lectures,
        'total_codes': total_codes,
        'used_codes': used_codes,
        'recent_actions': recent_actions,
    })


@admin_required
def invite_codes_view(request):
    codes_qs = InviteCode.objects.select_related('used_by', 'created_by').order_by('-created_at')
    paginator = Paginator(codes_qs, 20)
    page_number = request.GET.get('page')
    codes = paginator.get_page(page_number)
    return render(request, 'admin_panel/invite_codes.html', {'codes': codes})


@admin_required
@require_POST
def generate_codes_view(request):
    count = min(int(request.POST.get('count', 10)), 100)
    batch_name = request.POST.get('batch_name', '').strip()
    generated = []
    for _ in range(count):
        for _ in range(10):
            code = InviteCode.generate_code()
            if not InviteCode.objects.filter(code=code).exists():
                InviteCode.objects.create(code=code, batch_name=batch_name, created_by=request.user)
                generated.append(code)
                break
    AdminAuditLog.objects.create(
        admin_user=request.user,
        action=f'Сгенерировал {len(generated)} инвайт-кодов',
        details=f'Поток: {batch_name}'
    )
    messages.success(request, f'Сгенерировано {len(generated)} кодов.')
    return redirect('admin_invite_codes')


@admin_required
def export_codes_csv_view(request):
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="invite_codes.csv"'
    response.write('\ufeff')
    writer = csv.writer(response)
    writer.writerow(['Код', 'Использован', 'Кем', 'Поток', 'Создан'])
    for code in InviteCode.objects.select_related('used_by').order_by('-created_at'):
        writer.writerow([
            code.code,
            'Да' if code.is_used else 'Нет',
            code.used_by.username if code.used_by else '',
            code.batch_name,
            code.created_at.strftime('%d.%m.%Y %H:%M')
        ])
    return response


@admin_required
def users_list_view(request):
    search_query = request.GET.get('q', '').strip()
    students_qs = CustomUser.objects.filter(role=CustomUser.ROLE_STUDENT).order_by('-reputation_points')
    if search_query:
        students_qs = students_qs.filter(username__icontains=search_query)

    paginator = Paginator(students_qs, 20)
    page_number = request.GET.get('page')
    students = paginator.get_page(page_number)
    return render(request, 'admin_panel/users.html', {
        'students': students,
        'search_query': search_query,
    })


@admin_required
@require_POST
def adjust_rp_view(request, user_id):
    target = get_object_or_404(CustomUser, pk=user_id)
    points = int(request.POST.get('points', 0))
    reason = request.POST.get('reason', 'Ручная корректировка').strip()
    with transaction.atomic():
        add_reputation(target, points, reason)
        check_and_update_access(target)
    AdminAuditLog.objects.create(
        admin_user=request.user,
        action=f'Корректировка баллов: {points:+d}',
        target_user=target,
        details=reason
    )
    UserNotification.objects.create(
        user=target,
        title=f'Начисление баллов: {points:+d}',
        message=f'Причина: {reason}',
        notification_type=UserNotification.TYPE_INFO if points > 0 else UserNotification.TYPE_WARNING
    )
    messages.success(request, f'Рейтинг студента {target.username} изменен на {points:+d}.')
    return redirect('admin_users')


@admin_required
@require_POST
def reset_nickname_view(request, user_id):
    """
    Force reset of inappropriate nickname:
    - Current nickname logged in AdminAuditLog
    - Username replaced with student_<id> and display name 'Студент #<id>'
    - must_change_nickname flag set
    """
    target = get_object_or_404(CustomUser, pk=user_id, role=CustomUser.ROLE_STUDENT)
    reason = request.POST.get('reason', 'Ваш никнейм нарушает правила сообщества').strip()
    if not reason:
        reason = 'Ваш никнейм нарушает правила сообщества'

    old_username = target.username
    neutral_username = f"student_{target.id}"

    with transaction.atomic():
        target.username = neutral_username
        target.first_name = 'Студент'
        target.last_name = f'#{target.id}'
        target.must_change_nickname = True
        target.nickname_warning_text = reason
        target.save(update_fields=['username', 'first_name', 'last_name', 'must_change_nickname', 'nickname_warning_text'])

        AdminAuditLog.objects.create(
            admin_user=request.user,
            action='Сбросил непристойный никнейм',
            target_user=target,
            details=f'Предыдущий ник: "{old_username}". Причина: {reason}'
        )

        UserNotification.objects.create(
            user=target,
            title='Сброс имени пользователя администратором',
            message=f'Администрация временно изменила ваше имя на Студент #{target.id}. Причина: {reason}. Пожалуйста, укажите корректное имя в форме на сайте.',
            notification_type=UserNotification.TYPE_WARNING
        )

    messages.success(request, f'Никнейм {old_username} сброшен на {neutral_username}. Студенту выставлено требование смены имени.')
    return redirect('admin_users')


@admin_required
@require_POST
def send_user_notification_view(request, user_id):
    """Send personal notification to student."""
    target = get_object_or_404(CustomUser, pk=user_id, role=CustomUser.ROLE_STUDENT)
    title = request.POST.get('title', 'Сообщение от администрации').strip()
    message = request.POST.get('message', '').strip()
    if not message:
        messages.error(request, 'Текст сообщения не может быть пустым.')
        return redirect('admin_users')

    UserNotification.objects.create(
        user=target,
        title=title,
        message=message,
        notification_type=UserNotification.TYPE_ADMIN
    )
    AdminAuditLog.objects.create(
        admin_user=request.user,
        action='Отправил личное уведомление',
        target_user=target,
        details=f'{title}: {message[:100]}'
    )
    messages.success(request, f'Уведомление отправлено студенту {target.username}.')
    return redirect('admin_users')


@admin_required
@require_POST
def toggle_mute_view(request, user_id):
    """Toggle mute (prohibition on publishing lectures)."""
    target = get_object_or_404(CustomUser, pk=user_id, role=CustomUser.ROLE_STUDENT)
    target.is_muted = not target.is_muted
    target.save(update_fields=['is_muted'])

    action = 'Включил запрет публикации (Мут)' if target.is_muted else 'Снял запрет публикации'
    AdminAuditLog.objects.create(admin_user=request.user, action=action, target_user=target)
    
    UserNotification.objects.create(
        user=target,
        title='Статус публикации лекций изменен',
        message='Вам временно ограничен доступ к загрузке новых лекций.' if target.is_muted else 'Ограничение на загрузку лекций снято.',
        notification_type=UserNotification.TYPE_WARNING if target.is_muted else UserNotification.TYPE_INFO
    )
    messages.success(request, f'Статус ограничений публикации для {target.username} обновлен.')
    return redirect('admin_users')


@admin_required
@require_POST
def reset_password_view(request, user_id):
    """Generate 1-click temporary password for student."""
    target = get_object_or_404(CustomUser, pk=user_id, role=CustomUser.ROLE_STUDENT)
    
    # Generate secure readable temporary password
    chars = string.ascii_letters + string.digits
    rand_part = ''.join(secrets.choice(chars) for _ in range(8))
    temp_pass = f"Pass{rand_part}!"

    target.set_password(temp_pass)
    target.save(update_fields=['password'])

    AdminAuditLog.objects.create(
        admin_user=request.user,
        action='Сбросил пароль студенту',
        target_user=target,
        details=f'Сгенерирован новый пароль'
    )
    messages.success(request, f'Пароль для {target.username} сброшен! Новый временный пароль: {temp_pass}')
    return redirect('admin_users')


@admin_required
@require_POST
def ban_user_view(request, user_id):
    target = get_object_or_404(CustomUser, pk=user_id, role=CustomUser.ROLE_STUDENT)
    target.is_banned = not target.is_banned
    target.save(update_fields=['is_banned'])
    action = 'Заблокировал пользователя' if target.is_banned else 'Разблокировал пользователя'
    AdminAuditLog.objects.create(admin_user=request.user, action=action, target_user=target)
    messages.success(request, f'Статус блокировки {target.username} изменен.')
    return redirect('admin_users')


@admin_required
@require_POST
def unlock_user_view(request, user_id):
    target = get_object_or_404(CustomUser, pk=user_id, role=CustomUser.ROLE_STUDENT)
    unlock = request.POST.get('unlock', '1') == '1'
    target.has_unlocked_access = unlock
    target.save(update_fields=['has_unlocked_access'])
    action = 'Открыл доступ пользователю' if unlock else 'Закрыл доступ пользователю'
    AdminAuditLog.objects.create(admin_user=request.user, action=action, target_user=target)
    messages.success(request, f'Доступ для {target.username} изменен.')
    return redirect('admin_users')


@admin_required
def bounties_view(request):
    bounties = LectureBounty.objects.select_related('subject', 'created_by', 'fulfilled_by').order_by('-created_at')
    subjects = Subject.objects.all()
    return render(request, 'admin_panel/bounties.html', {'bounties': bounties, 'subjects': subjects})


@admin_required
@require_POST
def create_bounty_view(request):
    subject_id = request.POST.get('subject')
    topic_title = request.POST.get('topic_title', '').strip()
    description = request.POST.get('description', '').strip()
    reward_multiplier = int(request.POST.get('reward_multiplier', 2))
    if not topic_title or not subject_id:
        messages.error(request, 'Заполните все поля.')
        return redirect('admin_bounties')
    try:
        subject = Subject.objects.get(pk=subject_id)
    except Subject.DoesNotExist:
        messages.error(request, 'Предмет не найден.')
        return redirect('admin_bounties')
    LectureBounty.objects.create(
        subject=subject, topic_title=topic_title,
        description=description, reward_multiplier=reward_multiplier, created_by=request.user
    )
    AdminAuditLog.objects.create(
        admin_user=request.user, action='Создал Розыск лекции',
        details=f'{subject.name}: {topic_title}'
    )
    messages.success(request, 'Заказ на лекцию создан!')
    return redirect('admin_bounties')


@admin_required
def audit_log_view(request):
    logs_qs = AdminAuditLog.objects.select_related('admin_user', 'target_user', 'target_lecture').order_by('-created_at')
    paginator = Paginator(logs_qs, 25)
    page_number = request.GET.get('page')
    logs = paginator.get_page(page_number)
    return render(request, 'admin_panel/audit_log.html', {'logs': logs})


@admin_required
def stats_view(request):
    from django.db.models import Sum
    stats = {
        'total_students': CustomUser.objects.filter(role=CustomUser.ROLE_STUDENT).count(),
        'unlocked_students': CustomUser.objects.filter(role=CustomUser.ROLE_STUDENT, has_unlocked_access=True).count(),
        'total_lectures': Lecture.objects.count(),
        'published_lectures': Lecture.objects.filter(status=Lecture.STATUS_PUBLISHED).count(),
        'pending_lectures': Lecture.objects.filter(status=Lecture.STATUS_PENDING).count(),
        'golden_lectures': Lecture.objects.filter(is_golden=True).count(),
        'total_rp': CustomUser.objects.filter(role=CustomUser.ROLE_STUDENT).aggregate(Sum('reputation_points'))['reputation_points__sum'] or 0,
    }
    return render(request, 'admin_panel/stats.html', {'stats': stats})


@admin_required
def site_settings_view(request):
    if request.method == 'POST':
        mode = request.POST.get('access_mode', 'on_approve')
        PlatformSetting.set_setting('LECTURE_ACCESS_MODE', mode)
        AdminAuditLog.objects.create(
            admin_user=request.user,
            action=f'Изменил режим открытия доступа: {mode}'
        )
        messages.success(request, f'Режим доступа успешно обновлен на "{mode}".')
        return redirect('admin_settings')
    current_mode = PlatformSetting.get_setting('LECTURE_ACCESS_MODE', 'on_approve')
    return render(request, 'admin_panel/settings.html', {'current_mode': current_mode})


@admin_required
def admin_subjects_view(request):
    from django.db.models import Count
    subjects = Subject.objects.annotate(
        lectures_count=Count('lectures'),
        bounties_count=Count('bounties')
    ).order_by('semester', 'name')
    return render(request, 'admin_panel/subjects.html', {'subjects': subjects})


@admin_required
@require_POST
def create_subject_view(request):
    name = request.POST.get('name', '').strip()
    semester = int(request.POST.get('semester', 1) or 1)
    lecturer_name = request.POST.get('lecturer_name', '').strip()

    if not name:
        messages.error(request, 'Название предмета обязательно для заполнения.')
        return redirect('admin_subjects')

    if Subject.objects.filter(name__iexact=name).exists():
        messages.warning(request, f'Предмет «{name}» уже существует.')
        return redirect('admin_subjects')

    subject = Subject.objects.create(
        name=name,
        semester=semester,
        lecturer_name=lecturer_name
    )
    AdminAuditLog.objects.create(
        admin_user=request.user,
        action=f'Создал раздел/предмет «{subject.name}»',
        details=f'Семестр: {semester}, Преподаватель: {lecturer_name or "Не указан"}'
    )
    messages.success(request, f'Предмет «{subject.name}» успешно добавлен!')
    return redirect('admin_subjects')


@admin_required
@require_POST
def delete_subject_view(request, subject_id):
    subject = get_object_or_404(Subject, pk=subject_id)
    name = subject.name
    count = subject.lectures.count()
    if count > 0:
        messages.error(request, f'Нельзя удалить предмет «{name}», пока в нем есть прикрепленные лекции ({count} шт.).')
        return redirect('admin_subjects')

    subject.delete()
    AdminAuditLog.objects.create(
        admin_user=request.user,
        action=f'Удалил предмет «{name}»'
    )
    messages.success(request, f'Предмет «{name}» удален.')
    return redirect('admin_subjects')

