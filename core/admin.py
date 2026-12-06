from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from core.models import (
    CustomUser, InviteCode, Subject, Lecture, LecturePhoto, LectureBounty,
    LectureVote, ReputationLog, Badge, UserBadge, AdminAuditLog, PlatformSetting,
    UserNotification
)


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = ('username', 'email', 'role', 'reputation_points', 'rank_display', 'has_unlocked_access', 'is_banned', 'is_muted', 'must_change_nickname')
    list_filter = ('role', 'has_unlocked_access', 'is_banned', 'is_muted', 'must_change_nickname')
    fieldsets = UserAdmin.fieldsets + (
        ('База знаний', {
            'fields': ('role', 'has_unlocked_access', 'is_banned', 'is_muted', 'must_change_nickname', 'nickname_warning_text', 'reputation_points', 'streak_count', 'bio')
        }),
    )


@admin.register(InviteCode)
class InviteCodeAdmin(admin.ModelAdmin):
    list_display = ('code', 'is_used', 'used_by', 'batch_name', 'created_at')
    list_filter = ('is_used', 'batch_name')
    search_fields = ('code', 'batch_name', 'used_by__username')


class LecturePhotoInline(admin.TabularInline):
    model = LecturePhoto
    extra = 1


@admin.register(Lecture)
class LectureAdmin(admin.ModelAdmin):
    list_display = ('title', 'subject', 'author', 'status', 'is_golden', 'upvotes_count', 'published_at')
    list_filter = ('status', 'is_golden', 'subject')
    search_fields = ('title', 'content', 'author__username')
    inlines = [LecturePhotoInline]


@admin.register(LectureBounty)
class LectureBountyAdmin(admin.ModelAdmin):
    list_display = ('topic_title', 'subject', 'reward_multiplier', 'is_fulfilled', 'fulfilled_by', 'created_at')
    list_filter = ('is_fulfilled', 'reward_multiplier', 'subject')


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ('name', 'semester', 'lecturer_name')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(ReputationLog)
class ReputationLogAdmin(admin.ModelAdmin):
    list_display = ('user', 'points_change', 'reason', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('user__username', 'reason')


@admin.register(Badge)
class BadgeAdmin(admin.ModelAdmin):
    list_display = ('icon', 'name', 'slug', 'condition_key')


@admin.register(UserBadge)
class UserBadgeAdmin(admin.ModelAdmin):
    list_display = ('user', 'badge', 'awarded_at')


@admin.register(AdminAuditLog)
class AdminAuditLogAdmin(admin.ModelAdmin):
    list_display = ('admin_user', 'action', 'target_user', 'created_at')
    list_filter = ('action', 'created_at')


@admin.register(PlatformSetting)
class PlatformSettingAdmin(admin.ModelAdmin):
    list_display = ('key', 'value')


@admin.register(UserNotification)
class UserNotificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'title', 'notification_type', 'is_read', 'created_at')
    list_filter = ('notification_type', 'is_read', 'created_at')
    search_fields = ('user__username', 'title', 'message')
