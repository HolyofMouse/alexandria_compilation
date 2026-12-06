from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from core.models import Lecture, LectureBounty, Subject, CustomUser


def index_view(request):
    q = request.GET.get('q', '').strip()
    lectures = (
        Lecture.objects.filter(status=Lecture.STATUS_PUBLISHED)
        .select_related('author', 'subject')
        .prefetch_related('photos')
    )
    if q:
        lectures = lectures.filter(
            Q(title__icontains=q) |
            Q(subject__name__icontains=q) |
            Q(content__icontains=q)
        )
    lectures = lectures.order_by('-published_at')[:20]
    
    bounties = LectureBounty.objects.filter(is_fulfilled=False).select_related('subject')[:5]
    top_students = CustomUser.objects.filter(role=CustomUser.ROLE_STUDENT).order_by('-reputation_points')[:3]
    subjects = Subject.objects.all()
    
    return render(request, 'catalog/index.html', {
        'lectures': lectures,
        'bounties': bounties,
        'top_students': top_students,
        'subjects': subjects,
        'search_query': q,
    })


@login_required
def catalog_view(request):
    subject_slug = request.GET.get('subject', '').strip()
    sort = request.GET.get('sort', '-published_at')
    q = request.GET.get('q', '').strip()
    page_number = request.GET.get('page', 1)
    
    lectures = (
        Lecture.objects.filter(status=Lecture.STATUS_PUBLISHED)
        .select_related('author', 'subject')
        .prefetch_related('photos')
    )
    
    if q:
        lectures = lectures.filter(
            Q(title__icontains=q) |
            Q(subject__name__icontains=q) |
            Q(content__icontains=q)
        )
    
    if subject_slug:
        lectures = lectures.filter(subject__slug=subject_slug)
    
    golden = request.GET.get('golden', '')
    if golden:
        user = request.user
        if user.rank_title in ['legend', 'master'] or user.is_admin_role or user.is_staff:
            lectures = lectures.filter(is_golden=True)
        
    allowed_sorts = ['-published_at', '-upvotes_count', '-views_count', '-bookmarks_count']
    if sort in allowed_sorts:
        lectures = lectures.order_by(sort)
    else:
        lectures = lectures.order_by('-published_at')
    
    paginator = Paginator(lectures, 12)
    page_obj = paginator.get_page(page_number)
    
    subjects = Subject.objects.all()
    bounties = LectureBounty.objects.filter(is_fulfilled=False).select_related('subject')[:5]
    
    return render(request, 'catalog/catalog.html', {
        'lectures': page_obj,
        'page_obj': page_obj,
        'subjects': subjects,
        'bounties': bounties,
        'current_subject': subject_slug,
        'current_sort': sort,
        'search_query': q,
        'is_golden': golden,
    })

