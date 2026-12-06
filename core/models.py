import uuid
import os
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.conf import settings
from django.utils import timezone


def lecture_photo_path(instance, filename):
    ext = filename.split('.')[-1]
    filename = f'{uuid.uuid4()}.{ext}'
    return os.path.join('lectures', str(instance.lecture.id), filename)


class CustomUser(AbstractUser):
    ROLE_STUDENT = 'STUDENT'
    ROLE_ADMIN = 'ADMIN'
    ROLE_CHOICES = [
        (ROLE_STUDENT, 'Студент'),
        (ROLE_ADMIN, 'Администратор'),
    ]

    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default=ROLE_STUDENT)
    has_unlocked_access = models.BooleanField(default=False)
    is_banned = models.BooleanField(default=False)
    is_muted = models.BooleanField(default=False, help_text='Запрет на публикацию новых лекций')
    must_change_nickname = models.BooleanField(default=False, help_text='Требуется смена имени после модерации')
    nickname_warning_text = models.CharField(max_length=255, blank=True)
    reputation_points = models.IntegerField(default=0, db_index=True)
    streak_count = models.IntegerField(default=0)
    last_lecture_week = models.DateField(null=True, blank=True)
    recovery_code = models.CharField(max_length=64, blank=True, verbose_name="Резервный код восстановления")
    last_login_bonus_date = models.DateField(null=True, blank=True, verbose_name="Дата последнего ежедневного бонуса")
    daily_publish_streak = models.IntegerField(default=0, verbose_name="Серия ежедневных публикаций")
    last_publish_date = models.DateField(null=True, blank=True, verbose_name="Дата последней публикации лекции")
    avatar = models.ImageField(upload_to='avatars/', null=True, blank=True)
    bio = models.TextField(blank=True)

    @staticmethod
    def generate_recovery_code():
        import secrets
        chars = '23456789ABCDEFGHJKLMNPQRSTUVWXYZ'
        part1 = ''.join(secrets.choice(chars) for _ in range(4))
        part2 = ''.join(secrets.choice(chars) for _ in range(4))
        part3 = ''.join(secrets.choice(chars) for _ in range(4))
        return f'ALEX-{part1}-{part2}-{part3}'

    @property
    def handle(self):
        if self.username.startswith('@'):
            return self.username
        return f'@{self.username}'

    @property
    def display_name(self):
        if self.must_change_nickname and (self.username.startswith('student_') or self.username.startswith('@student_')):
            return f"Студент #{self.id}"
        full = self.get_full_name()
        if full:
            return full
        if self.first_name:
            return self.first_name
        return self.username[1:] if self.username.startswith('@') else self.username

    @property
    def rank_title(self):
        rp = self.reputation_points
        if rp >= 1000:
            return 'master'
        elif rp >= 500:
            return 'legend'
        elif rp >= 200:
            return 'keeper'
        elif rp >= 50:
            return 'scribe'
        return 'listener'

    @property
    def rank_display(self):
        ranks = {
            'listener': 'Слушатель',
            'scribe': 'Конспектатор',
            'keeper': 'Хранитель архива',
            'legend': 'Легенда кафедры',
            'master': 'Магистр Знаний',
        }
        return ranks.get(self.rank_title, 'Слушатель')

    @property
    def next_rank_rp(self):
        rp = self.reputation_points
        if rp < 50: return 50
        if rp < 200: return 200
        if rp < 500: return 500
        if rp < 1000: return 1000
        return None

    @property
    def next_rank_display(self):
        rp = self.reputation_points
        if rp < 50: return 'Конспектатор'
        if rp < 200: return 'Хранитель архива'
        if rp < 500: return 'Легенда кафедры'
        if rp < 1000: return 'Магистр Знаний'
        return None

    @property
    def rp_to_next_rank(self):
        nxt = self.next_rank_rp
        if nxt is not None:
            return max(0, nxt - self.reputation_points)
        return 0

    @property
    def next_rank_reward_hint(self):
        rp = self.reputation_points
        if rp < 50: return 'открытия полного доступа к чтению'
        if rp < 200: return 'скачивания архивов всех фото'
        if rp < 500: return 'раздела «Золотой фонд»'
        if rp < 1000: return 'официального именного сертификата'
        return ''

    @property
    def social_impact_count(self):
        """Total number of times user's notes helped classmates (views + upvotes)."""
        from django.db.models import Sum
        published = self.lectures.filter(status=Lecture.STATUS_PUBLISHED)
        total_upvotes = published.aggregate(total=Sum('upvotes_count'))['total'] or 0
        total_views = published.aggregate(total=Sum('views_count'))['total'] or 0
        return total_upvotes + total_views

    @property
    def rank_progress_percent(self):
        rp = self.reputation_points
        if rp < 50: return int((rp / 50) * 100)
        if rp < 200: return int(((rp - 50) / 150) * 100)
        if rp < 500: return int(((rp - 200) / 300) * 100)
        if rp < 1000: return int(((rp - 500) / 500) * 100)
        return 100

    @property
    def is_admin_role(self):
        return self.role == self.ROLE_ADMIN

    class Meta:
        verbose_name = 'Пользователь'
        verbose_name_plural = 'Пользователи'
        indexes = [
            models.Index(fields=['-reputation_points']),
            models.Index(fields=['role', 'has_unlocked_access']),
        ]

    def __str__(self):
        return f'{self.username} ({self.rank_display})'


class InviteCode(models.Model):
    code = models.CharField(max_length=20, unique=True)
    is_used = models.BooleanField(default=False)
    used_by = models.OneToOneField(
        CustomUser, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='used_invite_code'
    )
    batch_name = models.CharField(max_length=100, blank=True, help_text='Поток/Группа')
    created_by = models.ForeignKey(
        CustomUser, null=True, on_delete=models.SET_NULL, related_name='created_invite_codes'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    @staticmethod
    def generate_code():
        import random
        import string
        chars = string.ascii_uppercase + string.digits
        part1 = ''.join(random.choices(chars, k=4))
        part2 = ''.join(random.choices(chars, k=4))
        return f'UNI-{part1}-{part2}'

    def __str__(self):
        return f'{self.code} ({"использован" if self.is_used else "свободен"})'

    class Meta:
        verbose_name = 'Инвайт-код'
        verbose_name_plural = 'Инвайт-коды'
        indexes = [
            models.Index(fields=['code', 'is_used']),
        ]


class Subject(models.Model):
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True, blank=True)
    semester = models.IntegerField(default=1)
    lecturer_name = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.slug:
            from django.utils.text import slugify
            base_slug = slugify(self.name, allow_unicode=True)
            if not base_slug:
                import uuid
                base_slug = f"subject-{uuid.uuid4().hex[:8]}"
            slug = base_slug
            counter = 1
            while Subject.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = 'Предмет'
        verbose_name_plural = 'Предметы'
        ordering = ['name']


class LectureBounty(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name='bounties')
    topic_title = models.CharField(max_length=300)
    description = models.TextField(blank=True)
    reward_multiplier = models.IntegerField(default=2, choices=[(2, 'x2 RP'), (3, 'x3 RP')])
    bonus_rp = models.IntegerField(default=0, help_text='Фиксированный бонус RP дополнительно')
    is_fulfilled = models.BooleanField(default=False)
    fulfilled_by = models.ForeignKey(
        CustomUser, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='fulfilled_bounties'
    )
    fulfilled_lecture = models.OneToOneField(
        'Lecture', null=True, blank=True,
        on_delete=models.SET_NULL, related_name='bounty_fulfilled'
    )
    created_by = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='created_bounties'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'🎯 {self.subject.name}: {self.topic_title} (x{self.reward_multiplier} RP)'

    class Meta:
        verbose_name = 'Горячая лекция'
        verbose_name_plural = 'Горячие лекции'


class Lecture(models.Model):
    STATUS_PENDING = 'PENDING'
    STATUS_PUBLISHED = 'PUBLISHED'
    STATUS_REJECTED = 'REJECTED'
    STATUS_REVISION = 'REVISION'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'На модерации'),
        (STATUS_PUBLISHED, 'Опубликована'),
        (STATUS_REJECTED, 'Отклонена'),
        (STATUS_REVISION, 'На доработке'),
    ]

    title = models.CharField(max_length=300)
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name='lectures')
    bounty = models.ForeignKey(
        LectureBounty, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='submitted_lectures'
    )
    content = models.TextField()
    author = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='lectures')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    is_golden = models.BooleanField(default=False, help_text='Эталонный конспект')
    upvotes_count = models.IntegerField(default=0)
    bookmarks_count = models.IntegerField(default=0)
    views_count = models.IntegerField(default=0)
    moderator_comment = models.TextField(blank=True)
    moderated_by = models.ForeignKey(
        CustomUser, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='moderated_lectures'
    )
    lecture_date = models.DateField(
        default=timezone.now,
        verbose_name="Дата проведения лекции",
        help_text="Дата, когда проходила лекция"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    published_at = models.DateTimeField(null=True, blank=True)

    @property
    def topic(self):
        return self.title

    @topic.setter
    def topic(self, value):
        self.title = value

    @property
    def content_markdown(self):
        return self.content

    @content_markdown.setter
    def content_markdown(self, value):
        self.content = value

    def __str__(self):
        return f'{self.title} ({self.get_status_display()})'

    class Meta:
        verbose_name = 'Лекция'
        verbose_name_plural = 'Лекции'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', '-published_at']),
            models.Index(fields=['subject', 'status']),
            models.Index(fields=['author', 'status']),
        ]


class LecturePhoto(models.Model):
    lecture = models.ForeignKey(Lecture, on_delete=models.CASCADE, related_name='photos')
    image = models.ImageField(upload_to=lecture_photo_path)
    file_size = models.IntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Фото к "{self.lecture.title}"'

    @property
    def protected_url(self):
        from django.urls import reverse
        import os
        basename = os.path.basename(self.image.name)
        return reverse('protected_photo', kwargs={'lecture_id': self.lecture.id, 'filename': basename})

    class Meta:
        verbose_name = 'Фото лекции'
        verbose_name_plural = 'Фото лекций'


class LectureVote(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='votes')
    lecture = models.ForeignKey(Lecture, on_delete=models.CASCADE, related_name='votes')
    is_upvote = models.BooleanField(default=False)
    is_bookmarked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [['user', 'lecture']]
        verbose_name = 'Голос/Закладка'
        verbose_name_plural = 'Голоса/Закладки'

    def __str__(self):
        return f'{self.user.username} -> {self.lecture.title}'


class ReputationLog(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='reputation_logs')
    points_change = models.IntegerField()
    reason = models.CharField(max_length=500)
    related_lecture = models.ForeignKey(
        Lecture, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='reputation_logs'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        sign = '+' if self.points_change > 0 else ''
        return f'{sign}{self.points_change} RP -> {self.user.username}: {self.reason}'

    class Meta:
        verbose_name = 'История RP'
        verbose_name_plural = 'История RP'
        ordering = ['-created_at']


class Badge(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=100)
    description = models.TextField()
    icon = models.CharField(max_length=10, default='🏆')
    condition_key = models.CharField(max_length=50)

    def __str__(self):
        return f'{self.icon} {self.name}'

    class Meta:
        verbose_name = 'Бейдж'
        verbose_name_plural = 'Бейджи'


class UserBadge(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='user_badges')
    badge = models.ForeignKey(Badge, on_delete=models.CASCADE)
    awarded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [['user', 'badge']]
        verbose_name = 'Бейдж пользователя'
        verbose_name_plural = 'Бейджи пользователей'

    def __str__(self):
        return f'{self.badge.icon} {self.badge.name} -> {self.user.username}'


class AdminAuditLog(models.Model):
    admin_user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='audit_logs')
    action = models.CharField(max_length=200)
    target_user = models.ForeignKey(
        CustomUser, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='received_audit_logs'
    )
    target_lecture = models.ForeignKey(
        Lecture, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='audit_logs'
    )
    details = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'[{self.created_at.strftime("%d.%m.%Y %H:%M")}] {self.admin_user.username}: {self.action}'

    class Meta:
        verbose_name = 'Журнал аудита'
        verbose_name_plural = 'Журнал аудита'
        ordering = ['-created_at']


class PlatformSetting(models.Model):
    key = models.CharField(max_length=50, unique=True)
    value = models.CharField(max_length=255)

    @classmethod
    def get_setting(cls, key, default=None):
        try:
            return cls.objects.get(key=key).value
        except cls.DoesNotExist:
            return default

    @classmethod
    def set_setting(cls, key, value):
        obj, _ = cls.objects.update_or_create(key=key, defaults={'value': str(value)})
        return obj

    def __str__(self):
        return f'{self.key} = {self.value}'

    class Meta:
        verbose_name = 'Настройка платформы'
        verbose_name_plural = 'Настройки платформы'


class UserNotification(models.Model):
    TYPE_INFO = 'info'
    TYPE_SUCCESS = 'success'
    TYPE_WARNING = 'warning'
    TYPE_ADMIN = 'admin'
    TYPE_UPVOTE = 'upvote'
    TYPE_CHOICES = [
        (TYPE_INFO, 'Информация'),
        (TYPE_SUCCESS, 'Успех'),
        (TYPE_WARNING, 'Предупреждение'),
        (TYPE_ADMIN, 'Сообщение администрации'),
        (TYPE_UPVOTE, 'Реакция на конспект'),
    ]

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=200)
    message = models.TextField()
    notification_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default=TYPE_INFO)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Уведомление'
        verbose_name_plural = 'Уведомления'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'is_read', '-created_at']),
        ]

    def __str__(self):
        return f'{self.user.username}: {self.title}'
