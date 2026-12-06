from django.urls import path
from core.views import auth as auth_views
from core.views import catalog as catalog_views
from core.views import lecture as lecture_views
from core.views import leaderboard as leaderboard_views
from core.views import profile as profile_views
from core.views import moderation as moderation_views
from core.views import admin_panel as admin_views
from core.views import media as media_views

urlpatterns = [
    # Auth
    path('auth/register/', auth_views.register_view, name='register'),
    path('auth/success/', auth_views.registration_success_view, name='registration_success'),
    path('auth/recover/', auth_views.password_recover_view, name='password_recover'),
    path('auth/login/', auth_views.login_view, name='login'),
    path('auth/logout/', auth_views.logout_view, name='logout'),

    # Catalog
    path('', catalog_views.index_view, name='index'),
    path('catalog/', catalog_views.catalog_view, name='catalog'),

    # Lectures
    path('lecture/upload/', lecture_views.upload_lecture_view, name='upload_lecture'),
    path('lecture/<int:pk>/', lecture_views.lecture_detail_view, name='lecture_detail'),
    path('lecture/<int:pk>/download-zip/', lecture_views.download_lecture_zip_view, name='download_lecture_zip'),
    path('lecture/<int:pk>/print/', lecture_views.print_lecture_view, name='print_lecture'),
    path('lecture/<int:pk>/vote/', lecture_views.vote_lecture_view, name='vote_lecture'),
    path('lecture/<int:pk>/bookmark/', lecture_views.bookmark_lecture_view, name='bookmark_lecture'),

    # Protected media
    path('protected-media/lectures/<int:lecture_id>/<path:filename>', media_views.protected_photo_view, name='protected_photo'),

    # Leaderboard
    path('hall-of-fame/', leaderboard_views.hall_of_fame_view, name='hall_of_fame'),

    # Profile & Nickname & Notifications
    path('profile/', profile_views.my_profile_view, name='my_profile'),
    path('profile/<int:user_id>/', profile_views.profile_view, name='profile'),
    path('profile/certificate/', profile_views.certificate_view, name='certificate'),
    path('profile/change-nickname/', profile_views.change_nickname_view, name='change_nickname'),
    path('notifications/read-all/', profile_views.mark_notifications_read_view, name='mark_notifications_read'),

    # Moderation panel
    path('moderation/', moderation_views.moderation_queue_view, name='moderation_queue'),
    path('moderation/lecture/<int:pk>/', moderation_views.moderate_lecture_view, name='moderate_lecture'),
    path('moderation/lecture/<int:pk>/verdict/', moderation_views.verdict_view, name='verdict'),
    path('moderation/lecture/<int:pk>/delete/', moderation_views.delete_lecture_view, name='delete_lecture'),
    path('moderation/lecture/<int:pk>/delete-photo/<int:photo_id>/', moderation_views.delete_photo_view, name='delete_photo'),

    # Admin panel
    path('admin-panel/', admin_views.admin_dashboard_view, name='admin_dashboard'),
    path('admin-panel/invite-codes/', admin_views.invite_codes_view, name='admin_invite_codes'),
    path('admin-panel/invite-codes/generate/', admin_views.generate_codes_view, name='generate_codes'),
    path('admin-panel/invite-codes/export/', admin_views.export_codes_csv_view, name='export_codes_csv'),
    path('admin-panel/users/', admin_views.users_list_view, name='admin_users'),
    path('admin-panel/users/<int:user_id>/rp/', admin_views.adjust_rp_view, name='adjust_rp'),
    path('admin-panel/users/<int:user_id>/ban/', admin_views.ban_user_view, name='ban_user'),
    path('admin-panel/users/<int:user_id>/unlock/', admin_views.unlock_user_view, name='unlock_user'),
    path('admin-panel/users/<int:user_id>/reset-nickname/', admin_views.reset_nickname_view, name='admin_reset_nickname'),
    path('admin-panel/users/<int:user_id>/send-notification/', admin_views.send_user_notification_view, name='admin_send_notification'),
    path('admin-panel/users/<int:user_id>/toggle-mute/', admin_views.toggle_mute_view, name='admin_toggle_mute'),
    path('admin-panel/users/<int:user_id>/reset-password/', admin_views.reset_password_view, name='admin_reset_password'),
    path('admin-panel/bounties/', admin_views.bounties_view, name='admin_bounties'),
    path('admin-panel/bounties/create/', admin_views.create_bounty_view, name='create_bounty'),
    path('admin-panel/subjects/', admin_views.admin_subjects_view, name='admin_subjects'),
    path('admin-panel/subjects/create/', admin_views.create_subject_view, name='create_subject'),
    path('admin-panel/subjects/<int:subject_id>/delete/', admin_views.delete_subject_view, name='delete_subject'),
    path('admin-panel/audit/', admin_views.audit_log_view, name='audit_log'),
    path('admin-panel/stats/', admin_views.stats_view, name='admin_stats'),
    path('admin-panel/settings/', admin_views.site_settings_view, name='admin_settings'),
]
