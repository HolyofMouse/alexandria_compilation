from django.conf import settings
from core.models import CustomUser, Lecture


def check_and_update_access(user):
    """
    Update has_unlocked_access based on approved lectures and RP.
    Called after moderation decisions or manual adjustments.
    """
    if not user or user.role == CustomUser.ROLE_ADMIN or user.is_staff or user.is_superuser:
        if user and not user.has_unlocked_access:
            user.has_unlocked_access = True
            user.save(update_fields=['has_unlocked_access'])
        return

    published_count = Lecture.objects.filter(author=user, status=Lecture.STATUS_PUBLISHED).count()
    rp = user.reputation_points

    # Rule: Access requires at least 1 published lecture and non-negative RP (>= 0)
    # If student got penalized with -40 RP and is now negative, access revoked.
    should_have_access = (published_count >= 1) and (rp >= 0) and not user.is_banned

    if user.has_unlocked_access != should_have_access:
        user.has_unlocked_access = should_have_access
        user.save(update_fields=['has_unlocked_access'])
