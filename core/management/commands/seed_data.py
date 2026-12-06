import os
import random
import io
from PIL import Image, ImageDraw, ImageFont
from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from django.utils import timezone
from django.conf import settings
from core.models import (
    CustomUser, InviteCode, Subject, Lecture, LecturePhoto, LectureBounty,
    LectureVote, ReputationLog, Badge, UserBadge, AdminAuditLog, PlatformSetting
)


SUBJECTS_DATA = [
    {'name': 'Математический анализ', 'slug': 'matan', 'semester': 1, 'lecturer_name': 'проф. Иванов А.Б.'},
    {'name': 'Линейная алгебра', 'slug': 'linear-algebra', 'semester': 1, 'lecturer_name': 'доц. Петрова В.Г.'},
    {'name': 'Теория вероятностей и математическая статистика', 'slug': 'tvims', 'semester': 3, 'lecturer_name': 'проф. Сидоров Д.Е.'},
    {'name': 'Информатика и программирование', 'slug': 'cs', 'semester': 1, 'lecturer_name': 'доц. Козлова Ж.З.'},
    {'name': 'Общая физика', 'slug': 'physics', 'semester': 2, 'lecturer_name': 'проф. Николаев И.К.'},
]

BADGES_DATA = [
    {'slug': 'pioneer', 'name': 'Первопроходец', 'icon': '🚀', 'description': 'Опубликовал первую лекцию в базе знаний', 'condition_key': 'first_lecture'},
    {'slug': 'calligrapher', 'name': 'Каллиграф', 'icon': '✍️', 'description': 'Получил 3 эталонных конспекта', 'condition_key': 'golden_x3'},
    {'slug': 'bounty_hunter', 'name': 'Охотник за головами', 'icon': '🎯', 'description': 'Закрыл 3 лекции из Розыска', 'condition_key': 'bounty_x3'},
    {'slug': 'savior', 'name': 'Спаситель курса', 'icon': '🔥', 'description': 'Получил 50+ реакций «Спасло перед сессией»', 'condition_key': 'upvotes_50'},
    {'slug': 'streak', 'name': 'Ударник', 'icon': '⚡', 'description': 'Выкладывал лекции 3 недели подряд', 'condition_key': 'streak_3'},
]

LECTURES_DATA = [
    {
        'title': 'Пределы функций и замечательные пределы',
        'subject_slug': 'matan',
        'content': '''# Лекция 1: Пределы функций

## 1. Определение предела по Коши
Число A называется пределом функции f(x) при x→a, если:
∀ε > 0 ∃δ > 0: 0 < |x - a| < δ ⇒ |f(x) - A| < ε.

## 2. Теорема о сжатой переменной (о двух милиционерах)
Если в некоторой окрестности точки a выполняются неравенства:
g(x) ≤ f(x) ≤ h(x),
и при этом lim g(x) = lim h(x) = A при x→a, то и lim f(x) = A.

## 3. Первый замечательный предел:
lim (sin x / x) = 1 при x → 0.
Доказательство через сравнение площадей кругового сектора и треугольников:
cos x < sin x / x < 1.

## 4. Второй замечательный предел:
lim (1 + 1/x)^x = e ≈ 2.71828 при x → ∞.
Следствие: lim (1 + kx)^(1/x) = e^k.''',
        'is_golden': True,
        'upvotes_count': 38,
        'bookmarks_count': 14,
        'views_count': 192,
    },
    {
        'title': 'Производная функции: геометрический и физический смысл',
        'subject_slug': 'matan',
        'content': '''# Лекция 2: Производная и дифференциал

## Определение
Производная функции y = f(x) в точке x₀:
f'(x₀) = lim(Δx→0) [f(x₀ + Δx) - f(x₀)] / Δx.

## Геометрический смысл:
f'(x₀) = tg(α), где α — угол наклона касательной к графику функции в точке (x₀, f(x₀)).
Уравнение касательной: y - y₀ = f'(x₀)(x - x₀).

## Физический смысл:
Если s(t) — закон прямолинейного движения, то v(t) = s'(t) — мгновенная скорость.

## Основные формулы дифференцирования:
- (c·u)' = c·u'
- (u ± v)' = u' ± v'
- (u·v)' = u'v + uv'
- (u/v)' = (u'v - uv') / v²
- [f(g(x))]' = f'(g(x)) · g'(x)''',
        'is_golden': False,
        'upvotes_count': 22,
        'bookmarks_count': 8,
        'views_count': 110,
    },
    {
        'title': 'Матрицы и определители. Метод Крамера',
        'subject_slug': 'linear-algebra',
        'content': '''# Лекция: Матричная алгебра

## 1. Понятие матрицы
Матрица размера m × n — таблица чисел, состоящая из m строк и n столбцов.
Квадратная матрица: m = n.

## 2. Определитель (детерминант)
Для матрицы 2x2:
det [a b; c d] = a*d - b*c.

Для матрицы 3x3 (правило треугольников или разложение по строке):
det A = a11*A11 + a12*A12 + a13*A13.

## 3. Метод Крамера для решения СЛАУ
Если det(A) ≠ 0, то система n линейных уравнений имеет единственное решение:
x_i = det(A_i) / det(A),
где A_i получается заменой i-го столбца матрицы A столбцом свободных членов.''',
        'is_golden': True,
        'upvotes_count': 31,
        'bookmarks_count': 16,
        'views_count': 165,
    },
    {
        'title': 'Теоремы сложения и умножения вероятностей',
        'subject_slug': 'tvims',
        'content': '''# Лекция: Алгебра событий и формулы вероятностей

## Классическая вероятность:
P(A) = m / n, где n — общее число элементарных исходов, m — благоприятных.

## Теорема сложения вероятностей:
- Для несовместных событий: P(A + B) = P(A) + P(B).
- Для произвольных событий: P(A + B) = P(A) + P(B) - P(AB).

## Условная вероятность и теорема умножения:
P(B|A) = P(AB) / P(A).
P(AB) = P(A) · P(B|A) = P(B) · P(A|B).

## Формула полной вероятности и Байеса:
Пусть H1, H2, ..., Hn — полная группа гипотез.
P(A) = ∑ P(Hi) · P(A|Hi).
Формула Байеса (переоценка вероятностей гипотез):
P(Hk|A) = [P(Hk) · P(A|Hk)] / P(A).''',
        'is_golden': False,
        'upvotes_count': 19,
        'bookmarks_count': 7,
        'views_count': 89,
    },
    {
        'title': 'Сложность алгоритмов. Нотация Big O и сортировки',
        'subject_slug': 'cs',
        'content': '''# Лекция: Анализ алгоритмов и Big-O

## Определение Big-O:
f(n) = O(g(n)), если ∃ c > 0, n₀ > 0 такие, что ∀ n ≥ n₀: |f(n)| ≤ c|g(n)|.

## Основные классы сложности:
- O(1) — константное время (доступ по индексу в массиве)
- O(log n) — логарифмическое (бинарный поиск)
- O(n) — линейное (поиск минимума)
- O(n log n) — квазилинейное (Merge Sort, Quick Sort в среднем)
- O(n²) — квадратичное (Bubble Sort, Insertion Sort)
- O(2ⁿ) — экспоненциальное (перебор подмножеств)

## Пример реализации QuickSort на Python:
```python
def quicksort(arr):
    if len(arr) <= 1:
        return arr
    pivot = arr[len(arr) // 2]
    left = [x for x in arr if x < pivot]
    middle = [x for x in arr if x == pivot]
    right = [x for x in arr if x > pivot]
    return quicksort(left) + middle + quicksort(right)
```''',
        'is_golden': False,
        'upvotes_count': 26,
        'bookmarks_count': 12,
        'views_count': 135,
    },
    {
        'title': 'Законы сохранения в механике: импульс и энергия',
        'subject_slug': 'physics',
        'content': '''# Лекция: Законы сохранения

## 1. Закон сохранения импульса
Импульс материальной точки: p = m·v.
В замкнутой системе суммарный импульс сохраняется:
∑ p_i = const.

## 2. Работа и кинетическая энергия
Элементарная работа: dA = F · dr = F · cos(α) · ds.
Кинетическая энергия: E_k = m·v² / 2.
Теорема о кинетической энергии: A = ΔE_k.

## 3. Закон сохранения полной механической энергии
В поле действия консервативных сил полная механическая энергия сохраняется:
E = E_k + E_p = const.''',
        'is_golden': False,
        'upvotes_count': 17,
        'bookmarks_count': 6,
        'views_count': 82,
    },
    {
        'title': 'Неопределенный интеграл и метод интегрирования по частям',
        'subject_slug': 'matan',
        'content': '''# Лекция: Интегрирование по частям

## Формула:
∫ u dv = u·v - ∫ v du

## Основные типы применения:
1. Интегралы вида ∫ P(x)·e^(kx) dx, ∫ P(x)·sin(kx) dx, ∫ P(x)·cos(kx) dx:
   Берем u = P(x), dv = тригонометрическая/экспоненциальная часть.

2. Интегралы вида ∫ P(x)·ln(x) dx, ∫ P(x)·arcsin(x) dx, ∫ P(x)·arctg(x) dx:
   Берем u = трансцендентная функция, dv = P(x) dx.

## Пример:
∫ x·cos(x) dx:
u = x ⇒ du = dx
dv = cos(x)dx ⇒ v = sin(x)
∫ x·cos(x) dx = x·sin(x) - ∫ sin(x) dx = x·sin(x) + cos(x) + C.''',
        'is_golden': False,
        'upvotes_count': 23,
        'bookmarks_count': 9,
        'views_count': 114,
    },
    {
        'title': 'Метод Гаусса для систем линейных алгебраических уравнений',
        'subject_slug': 'linear-algebra',
        'content': '''# Лекция: Метод Гаусса

## Суть метода:
Прямой ход метода Гаусса заключается в последовательном исключении переменных с помощью элементарных строк расширенной матрицы [A|B]:
1. Перестановка строк.
2. Умножение строки на ненулевой скаляр.
3. Прибавление к одной строке другой строки, умноженной на число.

## Ступенчатый вид матрицы:
После прямого хода матрица приводится к верхнетреугольному виду.

## Обратный ход:
Начиная с последнего уравнения, находим неизвестные снизу вверх.

## Теорема Кронекера-Капелли:
СЛАУ совместна тогда и только тогда, когда ранг основной матрицы равен рангу расширенной матрицы:
rang(A) = rang(A|B).''',
        'is_golden': False,
        'upvotes_count': 20,
        'bookmarks_count': 7,
        'views_count': 96,
    },
]

BOUNTIES_DATA = [
    {
        'subject_slug': 'matan',
        'topic_title': 'Ряды Тейлора и разложение элементарных функций',
        'description': 'Требуется подробный конспект с формулой остаточного члена в форме Лагранжа и Пеано. Нужны примеры для sin(x), e^x, ln(1+x).',
        'reward_multiplier': 2
    },
    {
        'subject_slug': 'physics',
        'topic_title': 'Электромагнитная индукция. Уравнения Максвелла в интегральной форме',
        'description': 'Срочно к коллоквиуму! Закон Фарадея, правило Ленца, токи смещения.',
        'reward_multiplier': 2
    },
    {
        'subject_slug': 'tvims',
        'topic_title': 'Нормальный закон распределения и Центральная Предельная Теорема (ЦПТ)',
        'description': '🌟 Горящий заказ перед сессией! Подробные формулы функции Лапласа, правило 3-х сигм. Утроенная награда!',
        'reward_multiplier': 3
    },
]


def create_sample_photo(title, page_num):
    """Generate a clean mock lecture note photo using Pillow."""
    img = Image.new('RGB', (800, 1000), color=(248, 249, 250))
    draw = ImageDraw.Draw(img)

    # Header bar
    draw.rectangle([(0, 0), (800, 70)], fill=(37, 99, 235))
    draw.rectangle([(30, 90), (770, 95)], fill=(203, 213, 225))

    # Notebook ruling lines
    for y in range(120, 960, 30):
        draw.line([(40, y), (760, y)], fill=(226, 232, 240), width=1)
    
    # Margin line (notebook style)
    draw.line([(100, 80), (100, 980)], fill=(248, 113, 113), width=2)

    # Text content on mock paper
    try:
        font = ImageFont.load_default()
    except Exception:
        font = None

    draw.text((20, 25), f"АЛЕКСАНДРИЯ ВУЗ — КОНСПЕКТ #{page_num}", fill=(255, 255, 255), font=font)
    draw.text((120, 100), f"Тема: {title[:45]}...", fill=(30, 41, 59), font=font)
    draw.text((120, 130), f"Страница {page_num} | Одобрено модератором", fill=(100, 116, 139), font=font)

    # Some mock formulas / diagrams
    draw.rectangle([(130, 200), (700, 380)], outline=(148, 163, 184), width=2, fill=(255, 255, 255))
    draw.text((150, 220), "[ Блок основных теорем и определений ]", fill=(15, 23, 42), font=font)
    draw.text((150, 260), "lim(x->a) [f(x) / g(x)] = lim(x->a) [f'(x) / g'(x)]", fill=(30, 58, 138), font=font)
    draw.text((150, 300), "∫ f(x) dx = F(x) + C  |  det(A) != 0 => A^(-1) exists", fill=(30, 58, 138), font=font)
    draw.text((150, 340), "F = m*a  |  E = mc^2  |  P(A+B) = P(A) + P(B) - P(AB)", fill=(30, 58, 138), font=font)

    # Mock handwritten diagram
    draw.line([(200, 600), (600, 600)], fill=(71, 85, 105), width=3)
    draw.line([(200, 600), (200, 450)], fill=(71, 85, 105), width=3)
    draw.line([(200, 580), (350, 480)], fill=(225, 29, 72), width=3)
    draw.line([(350, 480), (550, 520)], fill=(225, 29, 72), width=3)
    draw.text((220, 440), "f(x) - график функции", fill=(225, 29, 72), font=font)

    draw.text((120, 920), "База знаний вуза | Защищенный документ", fill=(148, 163, 184), font=font)

    buf = io.BytesIO()
    img.save(buf, format='JPEG', quality=85)
    buf.seek(0)
    return buf.getvalue()


class Command(BaseCommand):
    help = 'Инициализация базы данных: админы, инвайт-коды, студенты, предметы, лекции, розыск'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('\n======================================================='))
        self.stdout.write(self.style.SUCCESS('🚀 НАЧАЛО ИНИЦИАЛИЗАЦИИ БАЗЫ ДАННЫХ (SEED DATA)'))
        self.stdout.write(self.style.SUCCESS('======================================================='))

        # 0. Platform Settings
        PlatformSetting.set_setting('LECTURE_ACCESS_MODE', 'on_approve')
        self.stdout.write('  ⚙️  Настройка LECTURE_ACCESS_MODE установлена в "on_approve"')

        # 1. Badges
        self.stdout.write('\n  📛 1. Создание каталога бейджей...')
        for b in BADGES_DATA:
            Badge.objects.update_or_create(slug=b['slug'], defaults={
                'name': b['name'], 'icon': b['icon'],
                'description': b['description'], 'condition_key': b['condition_key'],
            })
            self.stdout.write(f'     {b["icon"]} {b["name"]}')

        # 2. Four Admin Accounts
        self.stdout.write('\n  👑 2. Создание 4 аккаунтов администраторов...')
        admins = []
        admin_creds = [
            ('admin1', 'Admin1Secret2024!', 'admin1@lectures.uni.ru', 'Александр', 'Верховный'),
            ('admin2', 'Admin2Secret2024!', 'admin2@lectures.uni.ru', 'Елена', 'Модераторова'),
            ('admin3', 'Admin3Secret2024!', 'admin3@lectures.uni.ru', 'Дмитрий', 'Контроллеров'),
            ('admin4', 'Admin4Secret2024!', 'admin4@lectures.uni.ru', 'Ольга', 'Инспекторова'),
        ]
        for username, password, email, fname, lname in admin_creds:
            user, created = CustomUser.objects.get_or_create(username=username, defaults={
                'email': email,
                'role': CustomUser.ROLE_ADMIN,
                'is_staff': True,
                'is_superuser': True,
                'has_unlocked_access': True,
                'reputation_points': 5000,
                'first_name': fname,
                'last_name': lname,
            })
            user.set_password(password)
            user.role = CustomUser.ROLE_ADMIN
            user.is_staff = True
            user.is_superuser = True
            user.has_unlocked_access = True
            user.save()
            admins.append(user)
            status = 'создан' if created else 'обновлен'
            self.stdout.write(f'     ✅ {username} / {password} ({fname} {lname}) — {status}')

        # 3. Subjects
        self.stdout.write('\n  📚 3. Создание учебных предметов...')
        subjects = {}
        for s in SUBJECTS_DATA:
            subj, _ = Subject.objects.update_or_create(slug=s['slug'], defaults={
                'name': s['name'], 'semester': s['semester'], 'lecturer_name': s['lecturer_name'],
            })
            subjects[s['slug']] = subj
            self.stdout.write(f'     📖 {s["name"]} (семестр {s["semester"]})')

        # 4. Generate 20 Invite Codes
        self.stdout.write('\n  🔑 4. Генерация 20 уникальных инвайт-кодов...')
        free_codes = []
        for i in range(20):
            while True:
                code = InviteCode.generate_code()
                if not InviteCode.objects.filter(code=code).exists():
                    obj = InviteCode.objects.create(
                        code=code,
                        batch_name='Весенний семестр 2024 (Группа ИВТ-21)',
                        created_by=admins[0],
                    )
                    free_codes.append(code)
                    break

        self.stdout.write(f'     ✅ 20 инвайт-кодов сгенерировано и сохранено в базе данных')

        # 5. Six Test Students
        self.stdout.write('\n  🎓 5. Создание 6 тестовых студентов с разными рангами...')
        students_info = [
            # 1. Legend rank (>500 RP)
            ('student_legend', 'StudentPass123!', 'Мария', 'Волкова', 680, True, 3),
            # 2. Keeper rank (>200 RP)
            ('student_keeper', 'StudentPass123!', 'Алексей', 'Смирнов', 320, True, 2),
            # 3. Scribe rank (>50 RP)
            ('student_scribe', 'StudentPass123!', 'Дарья', 'Козлова', 95, True, 1),
            # 4. Scribe rank (>50 RP)
            ('student_scribe2', 'StudentPass123!', 'Иван', 'Петров', 60, True, 1),
            # 5. Listener rank (0 RP, locked)
            ('student_new', 'StudentPass123!', 'Анна', 'Новикова', 0, False, 0),
            # 6. Listener rank (0 RP, locked)
            ('student_newbie', 'StudentPass123!', 'Михаил', 'Федоров', 0, False, 0),
        ]

        students = []
        for username, pwd, fname, lname, rp, access, streak in students_info:
            user, created = CustomUser.objects.get_or_create(username=username, defaults={
                'email': f'{username}@student.uni.ru',
                'role': CustomUser.ROLE_STUDENT,
                'first_name': fname,
                'last_name': lname,
                'reputation_points': rp,
                'has_unlocked_access': access,
                'streak_count': streak,
            })
            user.set_password(pwd)
            user.first_name = fname
            user.last_name = lname
            user.reputation_points = rp
            user.has_unlocked_access = access
            user.streak_count = streak
            user.save()
            students.append(user)
            self.stdout.write(f'     🎓 {username} ({fname} {lname}) — {user.rank_display} ({rp} RP, доступ: {"ДА" if access else "НЕТ"})')

        # 6. Eight Published Lectures + Real Photo attachments
        self.stdout.write('\n  📖 6. Создание 8 лекций с прикрепленными фотографиями конспектов...')
        lectures_authors = [students[0], students[1], students[2], students[3], students[0], students[1], students[0], students[2]]

        for idx, ldata in enumerate(LECTURES_DATA):
            author = lectures_authors[idx % len(lectures_authors)]
            subject = subjects[ldata['subject_slug']]
            
            lecture, created = Lecture.objects.get_or_create(
                title=ldata['title'],
                defaults={
                    'subject': subject,
                    'author': author,
                    'content': ldata['content'],
                    'status': Lecture.STATUS_PUBLISHED,
                    'is_golden': ldata['is_golden'],
                    'upvotes_count': ldata['upvotes_count'],
                    'bookmarks_count': ldata['bookmarks_count'],
                    'views_count': ldata['views_count'],
                    'published_at': timezone.now(),
                    'moderated_by': admins[0],
                }
            )

            # Attach 2 mock photos to each lecture if none exist
            if not lecture.photos.exists():
                for page in range(1, 3):
                    photo_bytes = create_sample_photo(lecture.title, page)
                    lp = LecturePhoto(lecture=lecture, file_size=len(photo_bytes))
                    lp.image.save(f"note_p{page}.jpg", ContentFile(photo_bytes), save=True)

            golden_tag = '🌟 [ЭТАЛОН]' if ldata['is_golden'] else ''
            self.stdout.write(f'     📄 {lecture.title[:45]}... {golden_tag} (Автор: {author.username})')

        # 7. RP History Logs for Students
        self.stdout.write('\n  💎 7. Генерация журнала начислений RP...')
        # Clear existing logs for these users to prevent duplicate seeding
        ReputationLog.objects.filter(user__in=students[:4]).delete()

        rp_events = [
            (students[0], 50, 'Лекция «Пределы функций» успешно одобрена и опубликована'),
            (students[0], 150, '🌟 Бонус за эталонный конспект «Пределы функций»'),
            (students[0], 50, 'Лекция «Матрицы и определители» успешно одобрена и опубликована'),
            (students[0], 150, '🌟 Бонус за эталонный конспект «Матрицы и определители»'),
            (students[0], 50, 'Лекция «Сложность алгоритмов» опубликована'),
            (students[0], 100, '🎯 Закрыт Розыск лекции (бонус x2 RP)'),
            (students[0], 75, '⚡ Бонус за серию публикаций 3 недели подряд (бейдж «Ударник»)'),
            (students[0], 55, '🔥 11 голосов «Спасло перед сессией» от однокурсников'),
            (students[1], 50, 'Лекция «Производная функции» опубликована'),
            (students[1], 50, 'Лекция «Законы сохранения» опубликована'),
            (students[1], 100, '🎯 Закрыт Розыск лекции по физике (бонус x2 RP)'),
            (students[1], 70, '🔥 14 голосов «Спасло перед сессией» от студентов'),
            (students[1], 50, 'Лекция «Теория графов» опубликована'),
            (students[2], 50, 'Лекция «Теоремы сложения» опубликована'),
            (students[2], 45, '🔥 9 голосов «Спасло перед сессией»'),
            (students[3], 50, 'Первая лекция «Метод Гаусса» опубликована'),
            (students[3], 10, '🔥 2 голоса от одногруппников'),
        ]
        for user, pts, reason in rp_events:
            ReputationLog.objects.create(user=user, points_change=pts, reason=reason)

        # 8. Three Active Lecture Bounties (Розыск лекций)
        self.stdout.write('\n  🎯 8. Создание 3 заказов в блоке «Розыск лекций (Bounties)»...')
        for bdata in BOUNTIES_DATA:
            bounty, created = LectureBounty.objects.get_or_create(
                topic_title=bdata['topic_title'],
                defaults={
                    'subject': subjects[bdata['subject_slug']],
                    'description': bdata['description'],
                    'reward_multiplier': bdata['reward_multiplier'],
                    'is_fulfilled': False,
                    'created_by': admins[0],
                }
            )
            self.stdout.write(f'     🎯 [{bdata["reward_multiplier"]}x RP] {bdata["topic_title"]} ({subjects[bdata["subject_slug"]].name})')

        # 9. Badges assignment
        self.stdout.write('\n  🏆 9. Присвоение ачивок студентам...')
        badges_dict = {b.slug: b for b in Badge.objects.all()}

        if 'pioneer' in badges_dict:
            UserBadge.objects.get_or_create(user=students[0], badge=badges_dict['pioneer'])
            UserBadge.objects.get_or_create(user=students[1], badge=badges_dict['pioneer'])
            UserBadge.objects.get_or_create(user=students[2], badge=badges_dict['pioneer'])
            UserBadge.objects.get_or_create(user=students[3], badge=badges_dict['pioneer'])

        if 'calligrapher' in badges_dict:
            UserBadge.objects.get_or_create(user=students[0], badge=badges_dict['calligrapher'])

        if 'bounty_hunter' in badges_dict:
            UserBadge.objects.get_or_create(user=students[0], badge=badges_dict['bounty_hunter'])
            UserBadge.objects.get_or_create(user=students[1], badge=badges_dict['bounty_hunter'])

        if 'streak' in badges_dict:
            UserBadge.objects.get_or_create(user=students[0], badge=badges_dict['streak'])

        if 'savior' in badges_dict:
            UserBadge.objects.get_or_create(user=students[0], badge=badges_dict['savior'])

        # 10. Audit Log Initial Entry
        AdminAuditLog.objects.create(
            admin_user=admins[0],
            action='Инициализация базы данных',
            details='Команда seed_data: созданы 4 админа, 20 инвайтов, 6 студентов, 5 предметов, 8 лекций, 3 розыска'
        )

        self.stdout.write(self.style.SUCCESS('\n======================================================='))
        self.stdout.write(self.style.SUCCESS('✅ ВСЕ ДАННЫЕ УСПЕШНО ЗАГРУЖЕНЫ В БАЗУ ДАННЫХ!'))
        self.stdout.write(self.style.SUCCESS('=======================================================\n'))
