from django.db.models import Sum
from core.models import Badge, UserBadge, Lecture, LectureBounty, CustomUser


def check_badges(user):
    """Check and award badges based on user achievements."""
    if not user or user.role == CustomUser.ROLE_ADMIN:
        return

    published = Lecture.objects.filter(author=user, status=Lecture.STATUS_PUBLISHED)
    has_published = published.exists()

    # 1. Pioneer: first lecture in any subject or author published a lecture
    if has_published:
        _try_award(user, 'pioneer')

    # 2. Calligrapher: 3 golden notes
    if published.filter(is_golden=True).count() >= 3:
        _try_award(user, 'calligrapher')

    # 3. Bounty Hunter: fulfilled 3 bounties
    if LectureBounty.objects.filter(fulfilled_by=user, is_fulfilled=True).count() >= 3:
        _try_award(user, 'bounty_hunter')

    # 4. Savior: 50+ 🔥 reactions across all published lectures
    total_upvotes = published.aggregate(total=Sum('upvotes_count'))['total'] or 0
    if total_upvotes >= 50:
        _try_award(user, 'savior')

    # 5. Streak: 3 weeks streak
    if user.streak_count >= 3:
        if _try_award(user, 'streak'):
            # Bonus +75 RP for streak
            from core.services.reputation import add_reputation
            add_reputation(user, 75, 'Бонус за серию 3 недели подряд (бейдж «Ударник»)')


def _try_award(user, badge_slug):
    try:
        badge = Badge.objects.get(slug=badge_slug)
        user_badge, created = UserBadge.objects.get_or_create(user=user, badge=badge)
        return created
    except Badge.DoesNotExist:
        return False
