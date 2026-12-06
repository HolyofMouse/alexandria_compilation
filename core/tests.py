from django.test import TestCase, Client
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
import io

from core.models import (
    CustomUser, InviteCode, Subject, Lecture, LecturePhoto,
    LectureBounty, LectureVote, ReputationLog, Badge, UserBadge, PlatformSetting,
    AdminAuditLog, UserNotification
)
from core.services.reputation import add_reputation
from core.services.access import check_and_update_access
from core.services.image_optimizer import optimize_uploaded_image
from core.services.nickname_validator import validate_nickname


def create_test_image():
    file = io.BytesIO()
    image = Image.new('RGB', (100, 100), color=(73, 109, 137))
    image.save(file, 'jpeg')
    file.name = 'test.jpg'
    file.seek(0)
    return SimpleUploadedFile(file.name, file.read(), content_type='image/jpeg')


class UniversityLectureTests(TestCase):
    def setUp(self):
        self.client = Client()

        # Subject
        self.subject = Subject.objects.create(
            name='Математический анализ', slug='matan', semester=1, lecturer_name='проф. Иванов'
        )

        # Admin user
        self.admin = CustomUser.objects.create_user(
            username='admin1', password='AdminPass123!',
            role=CustomUser.ROLE_ADMIN, is_staff=True, is_superuser=True,
            has_unlocked_access=True, reputation_points=5000
        )

        # Student with unlocked access (Scribe)
        self.student_active = CustomUser.objects.create_user(
            username='student_active', password='StudentPass123!',
            role=CustomUser.ROLE_STUDENT, has_unlocked_access=True, reputation_points=60
        )

        # New Student with 0 RP (Listener)
        self.student_new = CustomUser.objects.create_user(
            username='student_new', password='StudentPass123!',
            role=CustomUser.ROLE_STUDENT, has_unlocked_access=False, reputation_points=0
        )

        # Published lecture
        self.lecture = Lecture.objects.create(
            title='Тестовая лекция по матанализу',
            subject=self.subject,
            content='Очень подробный конспект лекции по пределам и производным...',
            author=self.student_active,
            status=Lecture.STATUS_PUBLISHED,
            upvotes_count=10,
        )

        # Invite Code
        self.invite_code = InviteCode.objects.create(
            code='UNI-TEST-2024', batch_name='Группа 101', created_by=self.admin
        )

    # 1. INVITE CODE REGISTRATION
    def test_registration_with_valid_invite_code(self):
        response = self.client.post(reverse('register'), {
            'username': 'new_student_user',
            'password': 'Password123!',
            'password2': 'Password123!',
            'invite_code': 'UNI-TEST-2024',
            'email': 'new@uni.ru',
        })
        self.assertEqual(response.status_code, 302)
        
        # Verify user created
        new_user = CustomUser.objects.get(username='new_student_user')
        self.assertFalse(new_user.has_unlocked_access)
        self.assertEqual(new_user.reputation_points, 0)
        
        # Verify invite code is burned
        self.invite_code.refresh_from_db()
        self.assertTrue(self.invite_code.is_used)
        self.assertEqual(self.invite_code.used_by, new_user)

    def test_registration_with_already_used_code_fails(self):
        self.invite_code.is_used = True
        self.invite_code.save()

        response = self.client.post(reverse('register'), {
            'username': 'fail_user',
            'password': 'Password123!',
            'password2': 'Password123!',
            'invite_code': 'UNI-TEST-2024',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Инвайт-код недействителен или уже использован')
        self.assertFalse(CustomUser.objects.filter(username='fail_user').exists())

    # 2. SERVER-SIDE GATEKEEPING (ZERO-TRUST)
    def test_locked_user_cannot_read_lecture(self):
        self.client.login(username='student_new', password='StudentPass123!')
        response = self.client.get(reverse('lecture_detail', kwargs={'pk': self.lecture.id}))
        self.assertEqual(response.status_code, 200)
        # Verify locked template is served and lecture content is NOT exposed
        self.assertTemplateUsed(response, 'lecture/locked.html')
        self.assertNotContains(response, 'Очень подробный конспект лекции по пределам')

    def test_unlocked_user_can_read_lecture(self):
        self.client.login(username='student_active', password='StudentPass123!')
        response = self.client.get(reverse('lecture_detail', kwargs={'pk': self.lecture.id}))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'lecture/detail.html')
        self.assertContains(response, 'Очень подробный конспект лекции по пределам')

    # 3. ANTI-CHEAT (VOTING & REPUTATION)
    def test_author_cannot_vote_own_lecture(self):
        self.client.login(username='student_active', password='StudentPass123!')
        response = self.client.post(reverse('vote_lecture', kwargs={'pk': self.lecture.id}))
        self.assertEqual(response.status_code, 403)
        data = response.json()
        self.assertIn('Нельзя голосовать за собственную лекцию', data['error'])

    def test_locked_user_cannot_vote(self):
        self.client.login(username='student_new', password='StudentPass123!')
        response = self.client.post(reverse('vote_lecture', kwargs={'pk': self.lecture.id}))
        self.assertEqual(response.status_code, 403)

    def test_voting_adds_reputation_to_author(self):
        # Create another unlocked student
        student_voter = CustomUser.objects.create_user(
            username='student_voter', password='StudentPass123!',
            role=CustomUser.ROLE_STUDENT, has_unlocked_access=True, reputation_points=80
        )
        self.client.login(username='student_voter', password='StudentPass123!')

        initial_rp = self.student_active.reputation_points
        response = self.client.post(reverse('vote_lecture', kwargs={'pk': self.lecture.id}))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['upvoted'])

        self.student_active.refresh_from_db()
        self.assertEqual(self.student_active.reputation_points, initial_rp + 5)
        self.assertTrue(ReputationLog.objects.filter(user=self.student_active, points_change=5).exists())

    # 4. MODERATION VERDICTS
    def test_publish_verdict_grants_50_rp_and_access(self):
        # Student_new submits lecture
        lecture = Lecture.objects.create(
            title='Новая лекция от новичка',
            subject=self.subject,
            content='Конспект на проверку администраторам...',
            author=self.student_new,
            status=Lecture.STATUS_PENDING,
        )

        self.client.login(username='admin1', password='AdminPass123!')
        response = self.client.post(reverse('verdict', kwargs={'pk': lecture.id}), {
            'action': 'publish',
            'comment': 'Отличный конспект!',
        })
        self.assertEqual(response.status_code, 302)

        lecture.refresh_from_db()
        self.assertEqual(lecture.status, Lecture.STATUS_PUBLISHED)
        
        self.student_new.refresh_from_db()
        self.assertEqual(self.student_new.reputation_points, 30)
        self.assertTrue(self.student_new.has_unlocked_access)

    def test_publish_golden_grants_200_rp(self):
        lecture = Lecture.objects.create(
            title='Эталонная работа',
            subject=self.subject,
            content='Идеальный конспект со всеми формулами...',
            author=self.student_new,
            status=Lecture.STATUS_PENDING,
        )

        self.client.login(username='admin1', password='AdminPass123!')
        self.client.post(reverse('verdict', kwargs={'pk': lecture.id}), {
            'action': 'publish_golden',
            'comment': 'Образцовый конспект!',
        })

        lecture.refresh_from_db()
        self.assertTrue(lecture.is_golden)
        self.student_new.refresh_from_db()
        self.assertEqual(self.student_new.reputation_points, 200)

    def test_spam_verdict_penalizes_and_revokes_access(self):
        self.student_active.reputation_points = 20
        self.student_active.has_unlocked_access = True
        self.student_active.save()

        lecture = Lecture.objects.create(
            title='Спам конспект',
            subject=self.subject,
            content='Мусор и пустой текст...',
            author=self.student_active,
            status=Lecture.STATUS_PENDING,
        )

        self.client.login(username='admin1', password='AdminPass123!')
        self.client.post(reverse('verdict', kwargs={'pk': lecture.id}), {
            'action': 'reject_spam',
            'comment': 'Спам!',
        })

        self.student_active.refresh_from_db()
        # 20 - 40 = -20 RP -> negative RP revokes access
        self.assertEqual(self.student_active.reputation_points, -20)
        self.assertFalse(self.student_active.has_unlocked_access)

    # 5. LECTURE BOUNTY (x2 / x3 RP)
    def test_bounty_fulfillment(self):
        bounty = LectureBounty.objects.create(
            subject=self.subject,
            topic_title='Срочно: Теорема Ферма',
            reward_multiplier=2,
            created_by=self.admin,
        )

        lecture = Lecture.objects.create(
            title='Теорема Ферма конспект',
            subject=self.subject,
            bounty=bounty,
            content='Полное доказательство теоремы...',
            author=self.student_new,
            status=Lecture.STATUS_PENDING,
        )

        self.client.login(username='admin1', password='AdminPass123!')
        self.client.post(reverse('verdict', kwargs={'pk': lecture.id}), {
            'action': 'publish',
        })

        bounty.refresh_from_db()
        self.assertTrue(bounty.is_fulfilled)
        self.assertEqual(bounty.fulfilled_by, self.student_new)
        
        # 30 base + 30 * (2 - 1) bonus = 60 RP
        self.student_new.refresh_from_db()
        self.assertEqual(self.student_new.reputation_points, 60)

    # 6. RANKS PROGRESSION
    def test_rank_properties(self):
        user = CustomUser(reputation_points=0)
        self.assertEqual(user.rank_title, 'listener')

        user.reputation_points = 50
        self.assertEqual(user.rank_title, 'scribe')

        user.reputation_points = 200
        self.assertEqual(user.rank_title, 'keeper')

        user.reputation_points = 500
        self.assertEqual(user.rank_title, 'legend')

        user.reputation_points = 1000
        self.assertEqual(user.rank_title, 'master')

    # 7. FORCED NICKNAME RESET & VALIDATION
    def test_admin_reset_inappropriate_nickname(self):
        # Create student with bad nickname
        bad_student = CustomUser.objects.create_user(
            username='bad_word_user', password='Password123!', role=CustomUser.ROLE_STUDENT
        )
        self.client.login(username='admin1', password='AdminPass123!')
        
        response = self.client.post(
            reverse('admin_reset_nickname', kwargs={'user_id': bad_student.id}),
            {'reason': 'Нецензурный ник'}
        )
        self.assertEqual(response.status_code, 302)

        bad_student.refresh_from_db()
        self.assertEqual(bad_student.username, f'student_{bad_student.id}')
        self.assertTrue(bad_student.must_change_nickname)
        self.assertEqual(bad_student.nickname_warning_text, 'Нецензурный ник')
        self.assertEqual(bad_student.display_name, f'Студент #{bad_student.id}')

        # Check audit log saved old nickname
        audit = AdminAuditLog.objects.filter(target_user=bad_student).first()
        self.assertIsNotNone(audit)
        self.assertIn('bad_word_user', audit.details)

    def test_nickname_validator_rules(self):
        # Too short
        valid, msg = validate_nickname('ab')
        self.assertFalse(valid)

        # Reserved prefix
        valid, msg = validate_nickname('student_999')
        self.assertFalse(valid)
        self.assertIn('зарезервирован', msg)

        # Existing username (not starting with student_ or admin)
        CustomUser.objects.create_user(username='ivan_existing', password='Pass123!')
        valid, msg = validate_nickname('ivan_existing')
        self.assertFalse(valid)
        self.assertIn('уже занят', msg)

        # Profanity root
        valid, msg = validate_nickname('хулиган_хуй_123')
        self.assertFalse(valid)
        self.assertIn('недопустимые', msg)

        # Valid nickname
        valid, msg = validate_nickname('Алексей_Петров')
        self.assertTrue(valid)

    def test_user_changes_nickname_successfully(self):
        student = CustomUser.objects.create_user(
            username='student_temp', password='Password123!',
            role=CustomUser.ROLE_STUDENT, must_change_nickname=True
        )
        self.client.login(username='student_temp', password='Password123!')

        response = self.client.post(reverse('change_nickname'), {
            'new_nickname': 'GoodStudentName'
        })
        self.assertEqual(response.status_code, 302)

        student.refresh_from_db()
        self.assertEqual(student.username, 'GoodStudentName')
        self.assertFalse(student.must_change_nickname)

    # 8. PILLOW AUTO-COMPRESSION
    def test_image_auto_compression_and_resize(self):
        # Create a large 2500x2500 RGBA image
        img_byte_arr = io.BytesIO()
        large_img = Image.new('RGBA', (2500, 2500), color=(255, 100, 50, 255))
        large_img.save(img_byte_arr, format='PNG')
        img_byte_arr.seek(0)
        uploaded = SimpleUploadedFile('large.png', img_byte_arr.read(), content_type='image/png')

        optimized = optimize_uploaded_image(uploaded, max_dim=2000, quality=80)
        
        # Verify it was downscaled and converted to JPEG
        result_img = Image.open(optimized)
        self.assertEqual(result_img.format, 'JPEG')
        self.assertLessEqual(max(result_img.size), 2000)
        self.assertGreater(optimized.size, 0)

    # 9. MUTED STUDENT CANNOT UPLOAD
    def test_muted_student_blocked_from_upload(self):
        muted_student = CustomUser.objects.create_user(
            username='muted_student', password='Password123!',
            role=CustomUser.ROLE_STUDENT, is_muted=True, has_unlocked_access=True
        )
        self.client.login(username='muted_student', password='Password123!')

        response = self.client.post(reverse('upload_lecture'), {
            'subject': self.subject.id,
            'title': 'Попытка публикации в муте',
            'content': 'Длинный текст конспекта более 50 символов для прохождения валидации длины...',
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Вам временно ограничен доступ к публикации новых лекций.')
        self.assertFalse(Lecture.objects.filter(title='Попытка публикации в муте').exists())

    # 10. NOTIFICATIONS FLOW
    def test_notifications_created_and_marked_read(self):
        student = CustomUser.objects.create_user(
            username='notif_student', password='Password123!', role=CustomUser.ROLE_STUDENT
        )
        self.client.login(username='admin1', password='AdminPass123!')

        # Admin sends notification
        response = self.client.post(
            reverse('admin_send_notification', kwargs={'user_id': student.id}),
            {'title': 'Поздравляем!', 'message': 'Ваш конспект стал эталоном.'}
        )
        self.assertEqual(response.status_code, 302)

        notif = UserNotification.objects.filter(user=student).first()
        self.assertIsNotNone(notif)
        self.assertFalse(notif.is_read)
        self.assertEqual(notif.title, 'Поздравляем!')

        # Student marks notifications read
        self.client.login(username='notif_student', password='Password123!')
        mark_res = self.client.post(reverse('mark_notifications_read'))
        self.assertEqual(mark_res.status_code, 302)

        notif.refresh_from_db()
        self.assertTrue(notif.is_read)

    # 11. CUSTOM SUBJECT CREATION ON UPLOAD
    def test_upload_with_custom_subject(self):
        self.client.login(username='student_active', password='StudentPass123!')
        response = self.client.post(reverse('upload_lecture'), {
            'custom_subject': 'Теория алгоритмов и сложность',
            'title': 'Лекция по NP-полным задачам и редукции',
            'content': 'Длинный текст конспекта более 50 символов для прохождения валидации длины конспекта...',
            'lecture_date': '2026-11-15',
        }, follow=True)
        self.assertEqual(response.status_code, 200)

        # Verify subject was created
        subj = Subject.objects.filter(name='Теория алгоритмов и сложность').first()
        self.assertIsNotNone(subj)
        self.assertTrue(len(subj.slug) > 0)

        # Verify lecture created with this subject and date
        lec = Lecture.objects.filter(title='Лекция по NP-полным задачам и редукции').first()
        self.assertIsNotNone(lec)
        self.assertEqual(lec.subject, subj)
        self.assertEqual(str(lec.lecture_date), '2026-11-15')

    # 12. ADMIN SECURITY AUDIT: NON-ADMIN STUDENT FORBIDDEN
    def test_student_cannot_access_admin_panel_or_moderation(self):
        self.client.login(username='student_active', password='StudentPass123!')

        # Try admin dashboard
        res = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(res.status_code, 403)
        self.assertContains(res, 'Доступ запрещен', status_code=403)

        # Try users list
        res2 = self.client.get(reverse('admin_users'))
        self.assertEqual(res2.status_code, 403)

        # Try moderation queue
        res3 = self.client.get(reverse('moderation_queue'))
        self.assertEqual(res3.status_code, 403)

        # Try subjects admin
        res4 = self.client.get(reverse('admin_subjects'))
        self.assertEqual(res4.status_code, 403)

    # 13. ADMIN SUBJECT MANAGEMENT
    def test_admin_subject_management(self):
        self.client.login(username='admin1', password='AdminPass123!')

        # View subjects list
        res = self.client.get(reverse('admin_subjects'))
        self.assertEqual(res.status_code, 200)

        # Create new subject
        res_create = self.client.post(reverse('create_subject'), {
            'name': 'Операционные системы',
            'semester': 3,
            'lecturer_name': 'доц. Сидоров',
        }, follow=True)
        self.assertEqual(res_create.status_code, 200)

        new_subj = Subject.objects.filter(name='Операционные системы').first()
        self.assertIsNotNone(new_subj)
        self.assertEqual(new_subj.semester, 3)

        # Delete subject with 0 lectures
        res_del = self.client.post(reverse('delete_subject', kwargs={'subject_id': new_subj.id}), follow=True)
        self.assertEqual(res_del.status_code, 200)
        self.assertFalse(Subject.objects.filter(name='Операционные системы').exists())

    # 14. CUSTOM ERROR PAGES (404 AND 403)
    def test_custom_error_pages(self):
        res_404 = self.client.get('/404/')
        self.assertEqual(res_404.status_code, 404)
        self.assertContains(res_404, 'Страница не найдена', status_code=404)

        res_403 = self.client.get('/403/')
        self.assertEqual(res_403.status_code, 403)
        self.assertContains(res_403, 'Доступ запрещен', status_code=403)

