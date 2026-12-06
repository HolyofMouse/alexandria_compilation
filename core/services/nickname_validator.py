import re
from core.models import CustomUser


# Common profane roots/patterns to block inappropriate nicknames
FORBIDDEN_ROOTS = [
    'хуй', 'хуе', 'хуя', 'хули', 'пизд', 'пидор', 'пидар', 'ебат', 'ебан', 'ебал',
    'бля', 'бляд', 'сука', 'сучк', 'говно', 'гавн', 'дерьм', 'жоп', 'чмо', 'залуп',
    'мудак', 'дроч', 'шлюх', 'fuck', 'shit', 'bitch', 'asshole', 'cunt', 'dick', 'cock'
]


def validate_nickname(new_nick, current_user=None):
    """
    Validate requested student nickname:
    Returns (is_valid: bool, error_message: str)
    """
    if not new_nick:
        return False, 'Имя пользователя не может быть пустым.'

    nick = new_nick.strip()

    if len(nick) < 3:
        return False, 'Имя пользователя должно содержать минимум 3 символа.'
    if len(nick) > 30:
        return False, 'Имя пользователя не может превышать 30 символов.'

    # Allowed characters: latin, cyrillic, numbers, underscore, hyphen
    if not re.match(r'^[a-zA-Zа-яА-Я0-9_.-]+$', nick):
        return False, 'Разрешены только буквы, цифры, дефис и подчеркивание.'

    # Check reserved / temporary prefixes
    lower_nick = nick.lower()
    if lower_nick.startswith('student_') or lower_nick.startswith('студент_') or lower_nick.startswith('admin'):
        return False, 'Имена с префиксами student_, студент_ или admin зарезервированы системой.'

    # Profanity check
    for root in FORBIDDEN_ROOTS:
        if root in lower_nick:
            return False, 'Указанное имя содержит недопустимые или некорректные выражения.'

    # Uniqueness check
    qs = CustomUser.objects.filter(username__iexact=nick)
    if current_user:
        qs = qs.exclude(pk=current_user.pk)
    if qs.exists():
        return False, 'Это имя пользователя уже занято другим студентом.'

    return True, ''
