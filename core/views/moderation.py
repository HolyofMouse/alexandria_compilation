from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.db import transaction
from django.utils import timezone
import nh3
from core.models import Lecture, LecturePhoto, CustomUser, AdminAuditLog, Subject
from core.services.reputation import add_reputation
from core.services.access import check_and_update_access


def admin_required(view_func):
    from functools import wraps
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
def moderation_queue_view(request):
    pending = Lecture.objects.filter(status=Lecture.STATUS_PENDING).select_related('author', 'subject').order_by('-created_at')
    priority = pending.filter(author__reputation_points__gte=500)
    normal = pending.filter(author__reputation_points__lt=500)
    return render(request, 'moderation/queue.html', {
        'priority_lectures': priority, 'normal_lectures': normal,
        'total_pending': pending.count(),
    })


@admin_required
def moderate_lecture_view(request, pk):
    lecture = get_object_or_404(Lecture, pk=pk)
    photos = lecture.photos.all()
    subjects = Subject.objects.all()
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'edit':
            lecture.title = request.POST.get('title', lecture.title).strip()
            subject_id = request.POST.get('subject', '')
            try:
                lecture.subject = Subject.objects.get(pk=subject_id)
            except Subject.DoesNotExist:
                pass
            lecture_date_str = request.POST.get('lecture_date', '').strip()
            if lecture_date_str:
                try:
                    from datetime import datetime
                    lecture.lecture_date = datetime.strptime(lecture_date_str, '%Y-%m-%d').date()
                except ValueError:
                    pass
            lecture.content = nh3.clean(request.POST.get('content', lecture.content), tags=set())
            lecture.save()
            messages.success(request, 'Лекция обновлена.')
        elif action == 'add_photos':
            from core.views.lecture import validate_image
            new_photos = request.FILES.getlist('new_photos')
            added_count = 0
            for photo in new_photos:
                try:
                    validate_image(photo)
                    lp = LecturePhoto(lecture=lecture, file_size=photo.size)
                    lp.image.save(photo.name, photo, save=True)
                    added_count += 1
                except Exception as e:
                    messages.error(request, str(e))
            if added_count:
                messages.success(request, f'Успешно добавлено {added_count} фото.')
    return render(request, 'moderation/detail.html', {
        'lecture': lecture, 'photos': photos, 'subjects': subjects,
    })


@admin_required
@require_POST
def verdict_view(request, pk):
    lecture = get_object_or_404(Lecture, pk=pk)
    action = request.POST.get('action')
    comment = request.POST.get('comment', '').strip()
    
    with transaction.atomic():
        if action in ('publish', 'publish_golden'):
            is_golden = (action == 'publish_golden')
            lecture.status = Lecture.STATUS_PUBLISHED
            lecture.is_golden = is_golden
            lecture.published_at = timezone.now()
            lecture.moderated_by = request.user
            lecture.moderator_comment = comment
            lecture.save()

            # Automatic points calculation based on content type:
            # - Only photo: +5 RP
            # - Only text: +30 RP
            # - Text + photo together: +45 RP
            # - Golden lecture: 200 RP
            if is_golden:
                base_points = 50
                golden_bonus = 150
                total_publish = 200
                content_desc = 'эталонный конспект'
            else:
                golden_bonus = 0
                has_text = bool(lecture.content and len(lecture.content.strip()) >= 20)
                has_photos = lecture.photos.exists()

                if has_text and has_photos:
                    base_points = 45
                    content_desc = 'текст + фото'
                elif has_text:
                    base_points = 30
                    content_desc = 'текстовый конспект'
                elif has_photos:
                    base_points = 5
                    content_desc = 'фотографии конспекта'
                else:
                    base_points = 30
                    content_desc = 'конспект'
                total_publish = base_points

            add_reputation(
                lecture.author,
                total_publish,
                f'Лекция «{lecture.title}» ({content_desc}{", статус «Эталон»" if is_golden else ""})',
                lecture
            )
            check_and_update_access(lecture.author)

            # Bounty bonus if applicable
            if lecture.bounty and not lecture.bounty.is_fulfilled:
                bounty = lecture.bounty
                multiplier = bounty.reward_multiplier or 2
                bonus = base_points * (multiplier - 1) + getattr(bounty, 'bonus_rp', 0)
                if bonus > 0:
                    add_reputation(lecture.author, bonus, f'Бонус за Горячую лекцию x{bounty.reward_multiplier}', lecture)
                bounty.is_fulfilled = True
                bounty.fulfilled_by = lecture.author
                bounty.fulfilled_lecture = lecture
                bounty.save()

            AdminAuditLog.objects.create(
                admin_user=request.user,
                action='Опубликовал как Эталон' if is_golden else 'Опубликовал лекцию',
                target_user=lecture.author,
                target_lecture=lecture,
                details=f'+{total_publish} RP ({content_desc})'
            )

            from core.models import UserNotification
            msg_parts = [f'Твой конспект «{lecture.title}» по предмету {lecture.subject.name} опубликован (+{base_points} баллов: {content_desc}).']
            if is_golden:
                msg_parts.append(f'Присвоен знак образцового материала (+{golden_bonus} баллов)!')

            UserNotification.objects.create(
                user=lecture.author,
                title='Конспект опубликован!' if not is_golden else 'Образцовый конспект опубликован!',
                message=' '.join(msg_parts),
                notification_type=UserNotification.TYPE_SUCCESS
            )
            messages.success(request, f'Лекция опубликована: +{total_publish} RP автору ({content_desc}).')
        
        elif action == 'revision':
            lecture.status = Lecture.STATUS_REVISION
            lecture.moderated_by = request.user
            lecture.moderator_comment = comment
            lecture.save()
            AdminAuditLog.objects.create(admin_user=request.user, action='Вернул на доработку',
                target_user=lecture.author, target_lecture=lecture, details=comment)
            
            from core.models import UserNotification
            UserNotification.objects.create(
                user=lecture.author,
                title='Конспект возвращен на доработку',
                message=f'Комментарий модератора: {comment or "Пожалуйста, дополните или исправьте материал."}',
                notification_type=UserNotification.TYPE_WARNING
            )
            messages.warning(request, 'Лекция отправлена на доработку.')
        
        elif action == 'reject_spam':
            lecture.status = Lecture.STATUS_REJECTED
            lecture.moderated_by = request.user
            lecture.moderator_comment = comment or 'Нечитаемый материал или несоответствие предмету.'
            lecture.save()
            add_reputation(lecture.author, -40, f'Лекция отклонена', lecture)
            check_and_update_access(lecture.author)
            AdminAuditLog.objects.create(admin_user=request.user, action='Отклонил конспект',
                target_user=lecture.author, target_lecture=lecture, details='-40 RP')
            
            from core.models import UserNotification
            UserNotification.objects.create(
                user=lecture.author,
                title='Конспект отклонен',
                message=f'Загруженный материал не прошел проверку: {comment or "нечитаемый текст или спам"}. Списано -40 баллов.',
                notification_type=UserNotification.TYPE_WARNING
            )
            messages.error(request, 'Лекция отклонена. -40 RP.')
    
    return redirect('moderation_queue')


@admin_required
@require_POST
def delete_photo_view(request, pk, photo_id):
    lecture = get_object_or_404(Lecture, pk=pk)
    photo = get_object_or_404(LecturePhoto, pk=photo_id, lecture=lecture)
    import os
    if photo.image and os.path.exists(photo.image.path):
        os.remove(photo.image.path)
    photo.delete()
    AdminAuditLog.objects.create(admin_user=request.user, action='Удалил фото', target_lecture=lecture)
    messages.success(request, 'Фото удалено.')
    return redirect('moderate_lecture', pk=pk)


@admin_required
@require_POST
def delete_lecture_view(request, pk):
    lecture = get_object_or_404(Lecture, pk=pk)
    author = lecture.author
    was_published = (lecture.status == Lecture.STATUS_PUBLISHED)
    was_golden = lecture.is_golden
    title = lecture.title
    
    with transaction.atomic():
        if was_published:
            rp_to_remove = 200 if was_golden else 50
            add_reputation(author, -rp_to_remove, f'Удаление лекции «{title}» администратором {request.user.username}')
            check_and_update_access(author)
        
        AdminAuditLog.objects.create(
            admin_user=request.user,
            action=f'Удалил лекцию «{title}»',
            target_user=author,
            details=f'Статус был: {lecture.status}, RP автора скорректирован'
        )
        
        # Delete photo files
        for p in lecture.photos.all():
            import os
            if p.image and os.path.exists(p.image.path):
                os.remove(p.image.path)
        
        lecture.delete()
    
    messages.success(request, f'Лекция «{title}» удалена. Рейтинг и права автора обновлены.')
    return redirect('moderation_queue')
