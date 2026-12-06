from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.contrib import messages
from PIL import Image
import nh3
import os

from core.models import Lecture, LecturePhoto, LectureVote, Subject, LectureBounty
from core.services.reputation import add_reputation
from core.services.access import check_and_update_access


MAX_FILE_SIZE = 15 * 1024 * 1024
ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp'}


def validate_image(f):
    if f.size > MAX_FILE_SIZE:
        raise ValueError(f'Файл {f.name} превышает лимит 15 МБ.')
    ext = f.name.rsplit('.', 1)[-1].lower() if '.' in f.name else ''
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f'Недопустимый тип файла: {ext}.')
    try:
        f.seek(0)
        img = Image.open(f)
        img.verify()
        f.seek(0)
    except Exception:
        raise ValueError(f'Файл {f.name} не является корректным изображением.')
    return True


@login_required
def upload_lecture_view(request):
    user = request.user
    if user.is_banned:
        messages.error(request, 'Ваш аккаунт заблокирован.')
        return redirect('index')
    if user.is_muted:
        messages.error(request, 'Вам временно ограничен доступ к публикации новых лекций.')
        return redirect('my_profile')
    
    subjects = Subject.objects.all()
    bounties = LectureBounty.objects.filter(is_fulfilled=False).select_related('subject')
    
    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        subject_id = request.POST.get('subject', '')
        custom_subject = request.POST.get('custom_subject', '').strip()
        lecture_date_str = request.POST.get('lecture_date', '').strip()
        content = request.POST.get('content', '').strip()
        bounty_id = request.POST.get('bounty', '')
        content = nh3.clean(content, tags=set())
        
        errors = []
        if not title or len(title) < 5:
            errors.append('Название лекции слишком короткое (минимум 5 символов).')
        
        photos = request.FILES.getlist('photos')
        has_text = bool(content and len(content) >= 30)
        has_photos = bool(photos)

        if not has_text and not has_photos:
            errors.append('Добавьте текст конспекта (минимум 30 символов) или прикрепите хотя бы одну фотографию страниц лекции.')
        
        if not content and has_photos:
            content = f'Фотоматериалы конспекта лекции «{title}».'
        
        subject = None
        if custom_subject:
            # Look up or create custom subject
            subject, _ = Subject.objects.get_or_create(
                name=custom_subject,
                defaults={'semester': 1}
            )
        elif subject_id and subject_id != '__custom__':
            try:
                subject = Subject.objects.get(pk=subject_id)
            except Subject.DoesNotExist:
                errors.append('Выберите существующий предмет или укажите свой.')
        else:
            errors.append('Пожалуйста, выберите предмет из списка или укажите новый.')
        
        lecture_date = timezone.now().date()
        if lecture_date_str:
            try:
                from datetime import datetime
                lecture_date = datetime.strptime(lecture_date_str, '%Y-%m-%d').date()
            except ValueError:
                pass
        
        photos = request.FILES.getlist('photos')
        validated_photos = []
        for photo in photos:
            try:
                validate_image(photo)
                validated_photos.append(photo)
            except ValueError as e:
                errors.append(str(e))
        
        if errors:
            return render(request, 'lecture/upload.html', {
                'errors': errors, 'subjects': subjects, 'bounties': bounties,
                'title': title, 'content': content,
                'custom_subject': custom_subject,
                'lecture_date': lecture_date_str,
            })
        
        bounty = None
        if bounty_id:
            try:
                bounty = LectureBounty.objects.get(pk=bounty_id, is_fulfilled=False)
            except LectureBounty.DoesNotExist:
                pass
        
        from django.conf import settings as django_settings
        from core.models import PlatformSetting
        from core.services.image_optimizer import optimize_uploaded_image
        access_mode = PlatformSetting.get_setting('LECTURE_ACCESS_MODE', getattr(django_settings, 'LECTURE_ACCESS_MODE', 'on_approve'))
        
        with transaction.atomic():
            lecture = Lecture.objects.create(
                title=title, subject=subject, content=content,
                author=user, bounty=bounty, status=Lecture.STATUS_PENDING,
                lecture_date=lecture_date,
            )
            for photo in validated_photos:
                try:
                    optimized_photo = optimize_uploaded_image(photo)
                    lp = LecturePhoto(lecture=lecture, file_size=optimized_photo.size)
                    lp.image.save(optimized_photo.name, optimized_photo, save=True)
                except Exception:
                    lp = LecturePhoto(lecture=lecture, file_size=photo.size)
                    lp.image.save(photo.name, photo, save=True)
            
            if access_mode == 'on_submit' and not user.has_unlocked_access:
                user.has_unlocked_access = True
                user.save(update_fields=['has_unlocked_access'])

            # Daily lecture streak bonus calculation
            today = timezone.localdate()
            yesterday = today - timezone.timedelta(days=1)
            streak_bonus = 0

            if user.last_publish_date == today:
                # Already submitted today, maintain streak
                pass
            elif user.last_publish_date == yesterday:
                user.daily_publish_streak = (user.daily_publish_streak or 0) + 1
                user.streak_count = user.daily_publish_streak
                streak_bonus = min(user.daily_publish_streak * 5, 50)
                user.last_publish_date = today
                user.save(update_fields=['daily_publish_streak', 'streak_count', 'last_publish_date'])
                add_reputation(user, streak_bonus, f'Серия публикаций: {user.daily_publish_streak}-й день подряд (+{streak_bonus} RP)', lecture)
            else:
                user.daily_publish_streak = 1
                user.streak_count = 1
                streak_bonus = 5
                user.last_publish_date = today
                user.save(update_fields=['daily_publish_streak', 'streak_count', 'last_publish_date'])
                add_reputation(user, streak_bonus, f'Старт серии публикаций (1-й день: +{streak_bonus} RP)', lecture)
        
        messages.success(request, 'Лекция отправлена на модерацию!')
        return redirect('my_profile')
    
    bounty_id = request.GET.get('bounty', '')
    selected_bounty = None
    if bounty_id:
        try:
            selected_bounty = LectureBounty.objects.get(pk=bounty_id)
        except LectureBounty.DoesNotExist:
            pass
    
    return render(request, 'lecture/upload.html', {
        'subjects': subjects, 'bounties': bounties, 'selected_bounty': selected_bounty,
    })


@login_required
def lecture_detail_view(request, pk):
    user = request.user
    lecture = get_object_or_404(Lecture, pk=pk, status=Lecture.STATUS_PUBLISHED)
    
    can_read = (user.is_admin_role or user.is_staff or
                lecture.author == user or user.has_unlocked_access)
    
    if not can_read:
        return render(request, 'lecture/locked.html', {'lecture': lecture})
    
    with transaction.atomic():
        Lecture.objects.filter(pk=pk).update(views_count=F('views_count') + 1)
    lecture.refresh_from_db()
    
    user_vote = None
    try:
        user_vote = LectureVote.objects.get(user=user, lecture=lecture)
    except LectureVote.DoesNotExist:
        pass
    
    photos = lecture.photos.all()
    can_download = user.rank_title in ['keeper', 'legend', 'master'] or user.is_admin_role
    
    return render(request, 'lecture/detail.html', {
        'lecture': lecture, 'photos': photos,
        'user_vote': user_vote, 'can_download': can_download,
    })


@login_required
@require_POST
def vote_lecture_view(request, pk):
    user = request.user
    lecture = get_object_or_404(Lecture, pk=pk, status=Lecture.STATUS_PUBLISHED)
    
    if lecture.author == user:
        return JsonResponse({'error': 'Нельзя голосовать за собственную лекцию.'}, status=403)
    if not user.has_unlocked_access and not user.is_admin_role:
        return JsonResponse({'error': 'Доступ закрыт.'}, status=403)
    
    with transaction.atomic():
        vote, created = LectureVote.objects.select_for_update().get_or_create(user=user, lecture=lecture)
        if vote.is_upvote:
            vote.is_upvote = False
            vote.save()
            Lecture.objects.filter(pk=pk).update(upvotes_count=F('upvotes_count') - 1)
            add_reputation(lecture.author, -5, f'Снят голос 🔥 от {user.username}', lecture)
            lecture.refresh_from_db()
            return JsonResponse({'upvoted': False, 'count': lecture.upvotes_count})
        else:
            vote.is_upvote = True
            vote.save()
            Lecture.objects.filter(pk=pk).update(upvotes_count=F('upvotes_count') + 1)
            add_reputation(lecture.author, 5, f'Голос «Спасло» от {user.username}', lecture)
            lecture.refresh_from_db()
            
            from core.models import UserNotification
            UserNotification.objects.create(
                user=lecture.author,
                title='Твой конспект выручил студента!',
                message=f'Студент оценил твой конспект «{lecture.title}» (+5 баллов).',
                notification_type=UserNotification.TYPE_UPVOTE
            )
            return JsonResponse({'upvoted': True, 'count': lecture.upvotes_count})


@login_required
@require_POST
def bookmark_lecture_view(request, pk):
    user = request.user
    lecture = get_object_or_404(Lecture, pk=pk, status=Lecture.STATUS_PUBLISHED)
    
    if not user.has_unlocked_access and not user.is_admin_role:
        return JsonResponse({'error': 'Доступ закрыт.'}, status=403)
    
    with transaction.atomic():
        vote, created = LectureVote.objects.select_for_update().get_or_create(user=user, lecture=lecture)
        
        if not vote.is_bookmarked and user.rank_title == 'scribe':
            current = LectureVote.objects.filter(user=user, is_bookmarked=True).count()
            if current >= 5:
                return JsonResponse({'error': 'Лимит закладок: 5 для вашего ранга.'}, status=403)
        
        if vote.is_bookmarked:
            vote.is_bookmarked = False
            vote.save()
            Lecture.objects.filter(pk=pk).update(bookmarks_count=F('bookmarks_count') - 1)
            add_reputation(lecture.author, -2, f'Лекция удалена из закладок {user.username}', lecture)
            return JsonResponse({'bookmarked': False})
        else:
            vote.is_bookmarked = True
            vote.save()
            Lecture.objects.filter(pk=pk).update(bookmarks_count=F('bookmarks_count') + 1)
            add_reputation(lecture.author, 2, f'Лекция добавлена в закладки {user.username}', lecture)
            
            from core.models import UserNotification
            UserNotification.objects.create(
                user=lecture.author,
                title='Конспект сохранен в избранное',
                message=f'Студент сохранил твой конспект «{lecture.title}» к экзаменам (+2 балла).',
                notification_type=UserNotification.TYPE_INFO
            )
            return JsonResponse({'bookmarked': True})


@login_required
def download_lecture_zip_view(request, pk):
    """Download all photos of lecture as zip (only for rank keeper+ or admin)."""
    user = request.user
    lecture = get_object_or_404(Lecture, pk=pk, status=Lecture.STATUS_PUBLISHED)
    
    can_download = user.rank_title in ['keeper', 'legend', 'master'] or user.is_admin_role or user.is_staff
    if not can_download:
        return JsonResponse({'error': 'Доступно только со статуса «Хранитель архива» (200+ RP).'}, status=403)
    
    photos = lecture.photos.all()
    if not photos.exists():
        messages.warning(request, 'У этой лекции нет прикрепленных фотографий.')
        return redirect('lecture_detail', pk=pk)
    
    import io
    import zipfile
    from django.http import HttpResponse
    
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
        for idx, photo in enumerate(photos, 1):
            if photo.image and os.path.exists(photo.image.path):
                ext = photo.image.name.rsplit('.', 1)[-1]
                arcname = f"page_{idx:02d}_{os.path.basename(photo.image.name)}"
                zip_file.write(photo.image.path, arcname=arcname)
    
    buffer.seek(0)
    response = HttpResponse(buffer, content_type='application/zip')
    import urllib.parse
    filename = f"lecture_{lecture.id}_photos.zip"
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@login_required
def print_lecture_view(request, pk):
    """Printable version of lecture (for keeper+ or admin)."""
    user = request.user
    lecture = get_object_or_404(Lecture, pk=pk, status=Lecture.STATUS_PUBLISHED)
    
    can_access = (user.is_admin_role or user.is_staff or lecture.author == user or user.has_unlocked_access)
    if not can_access:
        return redirect('lecture_detail', pk=pk)
    
    photos = lecture.photos.all()
    return render(request, 'lecture/print.html', {
        'lecture': lecture,
        'photos': photos,
    })
