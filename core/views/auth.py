import re
import time
from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.views.decorators.http import require_http_methods
from django.contrib.auth.decorators import login_required
from core.models import InviteCode, CustomUser
from core.services.daily_bonus import award_daily_login_bonus


def check_rate_limit(request, key, max_attempts=5, timeout_seconds=900):
    """
    Helper for brute-force protection using session counters.
    Returns (is_allowed, remaining_seconds).
    """
    now = time.time()
    data = request.session.get(key, {'count': 0, 'first_attempt': now})

    # Reset if window expired
    if now - data.get('first_attempt', now) > timeout_seconds:
        request.session[key] = {'count': 1, 'first_attempt': now}
        return True, 0

    if data.get('count', 0) >= max_attempts:
        remaining = int(timeout_seconds - (now - data['first_attempt']))
        return False, max(remaining, 1)

    data['count'] = data.get('count', 0) + 1
    request.session[key] = data
    return True, 0


def reset_rate_limit(request, key):
    request.session.pop(key, None)


@require_http_methods(["GET", "POST"])
def register_view(request):
    if request.user.is_authenticated:
        return redirect('index')

    if request.method == 'POST':
        # Rate limit registration attempts
        allowed, wait_sec = check_rate_limit(request, 'register_attempts', max_attempts=10, timeout_seconds=900)
        if not allowed:
            mins = max(1, wait_sec // 60)
            return render(request, 'auth/register.html', {
                'errors': [f'Слишком много попыток регистрации. Пожалуйста, подождите {mins} мин. перед повтором.']
            })

        display_name = request.POST.get('display_name', '').strip()
        raw_username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        password2 = request.POST.get('password2', '').strip()
        invite_code = request.POST.get('invite_code', '').strip().upper()

        errors = []

        # If display_name not passed, default to clean username
        if not display_name and raw_username:
            display_name = raw_username.lstrip('@')

        # 1. Validate display name
        if not display_name or len(display_name) < 2:
            errors.append('Логин (отображаемое имя) должен содержать минимум 2 символа.')

        # 2. Validate username format
        clean_name = raw_username.lstrip('@')
        if not raw_username:
            errors.append('Введите юзернейм (например, @ivan_it).')
        elif not re.match(r'^[a-zA-Z0-9_]{3,30}$', clean_name):
            errors.append('Юзернейм должен содержать от 3 до 30 латинских букв, цифр или подчеркиваний.')
        else:
            # Check uniqueness
            if CustomUser.objects.filter(username__iexact=clean_name).exists() or CustomUser.objects.filter(username__iexact=f'@{clean_name}').exists():
                errors.append(f'Юзернейм @{clean_name} уже занят. Пожалуйста, выберите другой.')

        # 3. Validate password
        if not password or len(password) < 6:
            errors.append('Пароль должен быть минимум 6 символов.')
        if password != password2:
            errors.append('Пароли не совпадают.')

        # 4. Validate invite code
        code_obj = None
        if not invite_code:
            errors.append('Введите пригласительный инвайт-код.')
        else:
            try:
                code_obj = InviteCode.objects.get(code=invite_code, is_used=False)
            except InviteCode.DoesNotExist:
                errors.append('Инвайт-код недействителен или уже использован.')

        if errors:
            return render(request, 'auth/register.html', {
                'errors': errors,
                'display_name': display_name,
                'username': raw_username,
                'invite_code': invite_code
            })

        reset_rate_limit(request, 'register_attempts')

        # Generate unique recovery code
        rec_code = CustomUser.generate_recovery_code()

        # Create user (store clean_name as standard Django username)
        user = CustomUser.objects.create_user(
            username=clean_name,
            first_name=display_name,
            password=password,
            email='',
            role=CustomUser.ROLE_STUDENT,
            recovery_code=rec_code,
        )
        code_obj.is_used = True
        code_obj.used_by = user
        code_obj.save()

        # Log in the user
        login(request, user)
        request.session['just_registered_code'] = rec_code

        return redirect('registration_success')

    return render(request, 'auth/register.html', {
        'invite_code': request.GET.get('code', '')
    })


@login_required
def registration_success_view(request):
    """Show the newly generated recovery code with copy button and warning."""
    recovery_code = request.session.pop('just_registered_code', None) or request.user.recovery_code
    return render(request, 'auth/recovery_code.html', {
        'recovery_code': recovery_code,
        'user': request.user
    })


@require_http_methods(["GET", "POST"])
def login_view(request):
    if request.user.is_authenticated:
        return redirect('index')

    if request.method == 'POST':
        login_input = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()

        # Brute-force rate limiting: max 5 failed attempts per 5 minutes
        allowed, wait_sec = check_rate_limit(request, 'login_attempts', max_attempts=5, timeout_seconds=300)
        if not allowed:
            mins = max(1, wait_sec // 60)
            return render(request, 'auth/login.html', {
                'error': f'Слишком много неудачных попыток входа. Пожалуйста, подождите {mins} мин. перед повтором.',
                'username': login_input
            })

        user = None
        if login_input:
            # 1. Try exact username match
            user = authenticate(request, username=login_input, password=password)

            # 2. Try with or without @ prefix
            if not user:
                alt = login_input[1:] if login_input.startswith('@') else f'@{login_input}'
                user = authenticate(request, username=alt, password=password)

            # 3. Try lookup by first_name / display name
            if not user:
                matched_user = CustomUser.objects.filter(first_name__iexact=login_input).first()
                if matched_user:
                    user = authenticate(request, username=matched_user.username, password=password)

        if user:
            if user.is_banned:
                return render(request, 'auth/login.html', {
                    'error': 'Ваш аккаунт заблокирован администратором.',
                    'username': login_input
                })
            reset_rate_limit(request, 'login_attempts')
            login(request, user)
            # Award daily bonus on login strictly once per day
            award_daily_login_bonus(user, request)
            return redirect(request.GET.get('next', 'index'))
        else:
            return render(request, 'auth/login.html', {
                'error': 'Неверный логин/@юзернейм или пароль.',
                'username': login_input
            })

    return render(request, 'auth/login.html', {})


@require_http_methods(["GET", "POST"])
def password_recover_view(request):
    """Password recovery via @username/login and recovery code with brute-force rate-limiting."""
    if request.method == 'POST':
        # Brute-force rate limiting: max 5 attempts per 15 minutes
        allowed, wait_sec = check_rate_limit(request, 'recover_attempts', max_attempts=5, timeout_seconds=900)
        if not allowed:
            mins = max(1, wait_sec // 60)
            return render(request, 'auth/recover.html', {
                'errors': [f'Слишком много попыток восстановления. В целях безопасности доступ заблокирован на {mins} мин.']
            })

        identifier = request.POST.get('identifier', '').strip()
        recovery_code = request.POST.get('recovery_code', '').strip().upper()
        password = request.POST.get('password', '').strip()
        password2 = request.POST.get('password2', '').strip()

        errors = []
        if not identifier:
            errors.append('Укажите ваш логин или @юзернейм.')
        if not recovery_code:
            errors.append('Введите резервный код восстановления.')
        if not password or len(password) < 6:
            errors.append('Новый пароль должен содержать минимум 6 символов.')
        if password != password2:
            errors.append('Введенные пароли не совпадают.')

        user = None
        if identifier and recovery_code and not errors:
            alt_handle = identifier if identifier.startswith('@') else f'@{identifier}'
            clean_handle = identifier[1:] if identifier.startswith('@') else identifier

            user = CustomUser.objects.filter(username__iexact=identifier).first() or \
                   CustomUser.objects.filter(username__iexact=alt_handle).first() or \
                   CustomUser.objects.filter(username__iexact=clean_handle).first() or \
                   CustomUser.objects.filter(first_name__iexact=identifier).first()

            if not user or not user.recovery_code or user.recovery_code.strip().upper() != recovery_code:
                errors.append('Пользователь с указанным логином и резервным кодом не найден. Проверьте правильность введенных данных.')

        if errors:
            return render(request, 'auth/recover.html', {
                'errors': errors,
                'identifier': identifier,
                'recovery_code': recovery_code
            })

        reset_rate_limit(request, 'recover_attempts')

        # Successfully matched user and recovery code
        new_recovery_code = CustomUser.generate_recovery_code()
        user.set_password(password)
        user.recovery_code = new_recovery_code
        user.save()

        return render(request, 'auth/recover_success.html', {
            'user': user,
            'new_recovery_code': new_recovery_code
        })

    return render(request, 'auth/recover.html', {})


@login_required
def logout_view(request):
    logout(request)
    return redirect('login')
