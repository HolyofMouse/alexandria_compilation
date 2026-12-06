from django.http import FileResponse, Http404
from django.contrib.auth.decorators import login_required
from django.conf import settings
from core.models import LecturePhoto, Lecture
import os


@login_required
def protected_photo_view(request, lecture_id, filename):
    user = request.user
    
    try:
        lecture = Lecture.objects.get(pk=lecture_id)
    except Lecture.DoesNotExist:
        raise Http404
    
    if not (user.is_admin_role or user.is_staff or
            lecture.author == user or
            (user.has_unlocked_access and lecture.status == Lecture.STATUS_PUBLISHED)):
        raise Http404
    
    file_path = os.path.join(settings.MEDIA_ROOT, 'lectures', str(lecture_id), filename)
    if not os.path.exists(file_path):
        raise Http404
    
    return FileResponse(open(file_path, 'rb'))
