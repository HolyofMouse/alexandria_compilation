from django.db import transaction
from django.utils import timezone
from core.models import CustomUser, UserNotification
from core.services.reputation import add_reputation


def award_daily_login_bonus(user, request=None):
    """
    Awards daily login bonus (+5 RP) strictly once per calendar day.
    Uses select_for_update inside an atomic transaction to prevent any race condition.
    Also caches check in session to completely skip DB locks on subsequent requests.
    """
    if not user or not user.is_authenticated:
        return False

    today = timezone.localdate()

    # 1. Fast path: check session cache
    if request and request.session.get('daily_bonus_awarded_date') == str(today):
        return False

    # 2. Strict atomic DB check with row-level lock
    awarded = False
    with transaction.atomic():
        locked_user = CustomUser.objects.select_for_update().get(pk=user.pk)
        if locked_user.last_login_bonus_date != today:
            locked_user.last_login_bonus_date = today
            locked_user.save(update_fields=['last_login_bonus_date'])
            add_reputation(locked_user, 5, 'Ежедневный вход на платформу')
            UserNotification.objects.create(
                user=locked_user,
                title='Ежедневная награда',
                message='Вам начислено +5 баллов за первый вход сегодня.',
                notification_type=UserNotification.TYPE_SUCCESS
            )
            awarded = True

    if request:
        request.session['daily_bonus_awarded_date'] = str(today)

    return awarded
