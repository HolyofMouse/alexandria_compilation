from django.utils import timezone
from core.services.daily_bonus import award_daily_login_bonus


class DailyActivityMiddleware:
    """
    Middleware ensuring active authenticated users receive their daily login bonus (+5 RP)
    on their first full-page visit of the calendar day.
    Subsequent requests, AJAX/HTMX, notifications, F5 reloads, and POSTs are skipped instantly
    via session cache and atomic DB locks.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        # Only process for authenticated users on standard GET page views
        if (
            request.user.is_authenticated
            and request.method == 'GET'
            and response.status_code == 200
            and not request.headers.get('HX-Request')
            and not request.headers.get('x-requested-with') == 'XMLHttpRequest'
            and not request.path.startswith('/static/')
            and not request.path.startswith('/media/')
            and not request.path.startswith('/admin/')
            and not request.path.startswith('/django-admin/')
            and not request.path.startswith('/notifications/')
            and not request.path.startswith('/api/')
        ):
            today = str(timezone.localdate())
            # Skip instantly if this session already checked today
            if request.session.get('daily_bonus_awarded_date') != today:
                try:
                    award_daily_login_bonus(request.user, request)
                except Exception:
                    pass

        return response
