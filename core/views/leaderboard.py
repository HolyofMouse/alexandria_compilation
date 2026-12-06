from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Sum
from core.models import CustomUser, Badge, UserBadge, Subject, Lecture


@login_required
def hall_of_fame_view(request):
    period = request.GET.get('period', 'month')
    subject_slug = request.GET.get('subject', '')

    students = CustomUser.objects.filter(role=CustomUser.ROLE_STUDENT)
    subjects = Subject.objects.all()

    # Subject leaders calculation
    subject_leaders = []
    for s in subjects:
        top_author = (
            Lecture.objects.filter(subject=s, status=Lecture.STATUS_PUBLISHED)
            .values('author__username', 'author__first_name', 'author__last_name', 'author__id')
            .annotate(total_lectures=Count('id'), total_upvotes=Sum('upvotes_count'))
            .order_by('-total_upvotes', '-total_lectures')
            .first()
        )
        if top_author:
            subject_leaders.append({
                'subject': s,
                'author_name': f"{top_author['author__first_name']} {top_author['author__last_name']}".strip() or top_author['author__username'],
                'username': top_author['author__username'],
                'user_id': top_author['author__id'],
                'lectures_count': top_author['total_lectures'],
                'upvotes_count': top_author['total_upvotes'] or 0,
            })

    if subject_slug:
        # Filter students who contributed to this subject
        students_with_subject = (
            Lecture.objects.filter(subject__slug=subject_slug, status=Lecture.STATUS_PUBLISHED)
            .values_list('author_id', flat=True)
        )
        students = students.filter(id__in=students_with_subject)

    ranked_students = list(students.order_by('-reputation_points'))
    top3 = ranked_students[:3]
    rest = ranked_students[3:]

    all_badges = Badge.objects.all()
    user_badges_ids = set(
        UserBadge.objects.filter(user=request.user).values_list('badge_id', flat=True)
    )

    ranks_info = [
        {
            'name': 'Слушатель', 'rp': '0 RP', 'icon': '🔒',
            'desc': 'Только просмотр витрины метаданных. Чтение лекций закрыто до публикации первой работы.'
        },
        {
            'name': 'Конспектатор', 'rp': 'от 50 RP (мин. 1 лекция)', 'icon': '📘',
            'desc': 'Открыт доступ ко всем обычным лекциям и фото. До 5 закладок в избранном.'
        },
        {
            'name': 'Хранитель архива', 'rp': 'от 200 RP', 'icon': '⚡',
            'desc': 'Безлимитное избранное, скачивание всех фото лекции единым архивом (.ZIP), версия для печати.'
        },
        {
            'name': 'Легенда кафедры', 'rp': 'от 500 RP', 'icon': '👑',
            'desc': 'Fast-Track приоритетная модерация лекций, эксклюзивный доступ к разделу «🌟 Золотой фонд к сессии», золотая рамка.'
        },
        {
            'name': 'Магистр Знаний', 'rp': 'от 1000 RP', 'icon': '🎓',
            'desc': 'Генерация официального именного Сертификата Почетного Автора ВУЗа с уникальным кодом верификации для повышенной стипендии!'
        },
    ]

    return render(request, 'leaderboard/index.html', {
        'top3': top3,
        'rest': rest,
        'all_badges': all_badges,
        'user_badges_ids': user_badges_ids,
        'period': period,
        'subjects': subjects,
        'current_subject': subject_slug,
        'subject_leaders': subject_leaders,
        'ranks_info': ranks_info,
    })
