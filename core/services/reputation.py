from django.db import transaction
from django.db.models import F
from core.models import CustomUser, ReputationLog


@transaction.atomic
def add_reputation(user, points, reason, related_lecture=None):
    CustomUser.objects.filter(pk=user.pk).update(
        reputation_points=F('reputation_points') + points
    )
    user.refresh_from_db()
    ReputationLog.objects.create(
        user=user, points_change=points, reason=reason, related_lecture=related_lecture,
    )
    try:
        from core.services.badges import check_badges
        check_badges(user)
    except Exception:
        pass
    return user
