from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from .models import (
    EmailVerificationOTP,
    OTPBlockedError,
    OTPExpiredError,
    OTPInvalidError,
    User,
)
from .serializers import UserRegistrationSerializer
from .utils import send_otp


class TestUserModel(TestCase):
    def test_create_user_hashes_password_and_normalizes_email(self):
        user = User.objects.create_user(
            email="TestUser@Example.com",
            password="secret123",
            username="testuser",
            first_name="Test",
            last_name="User",
        )

        self.assertEqual(user.email, "TestUser@example.com")
        self.assertTrue(user.check_password("secret123"))
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_verified)
        self.assertFalse(user.is_staff)

    def test_create_user_requires_email(self):
        with self.assertRaisesMessage(ValueError, "Email field is required"):
            User.objects.create_user(
                email="",
                password="secret123",
                username="missingemail",
            )

    def test_create_superuser_sets_staff_and_permissions_flags(self):
        admin = User.objects.create_superuser(
            email="admin@campushub.com",
            password="admin123",
            username="admin",
        )

        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_active)
        self.assertTrue(admin.is_verified)

    def test_user_string_and_full_name_helpers(self):
        user = User.objects.create_user(
            email="jane@campushub.com",
            password="secret123",
            username="jane",
            first_name="Jane",
            last_name="Doe",
        )

        self.assertEqual(str(user), "jane@campushub.com")
        self.assertEqual(user.get_full_name, "Jane Doe")


class TestEmailVerificationOTP(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="verify@example.com",
            password="secret123",
            username="verifyuser",
        )
        self.otp = EmailVerificationOTP.objects.create(
            user=self.user, code="initial-code"
        )

    @patch("apps.accounts.models.generate_otp", return_value=123456)
    def test_generate_and_verify_successfully(self, mock_generate_otp):
        self.otp.generate()

        self.otp.verify("123456")
        self.assertTrue(self.otp.is_used)
        self.assertEqual(self.otp.attempts, 1)
        mock_generate_otp.assert_called_once()

    def test_verify_rejects_expired_code(self):
        self.otp.created_at = timezone.now() - timedelta(minutes=16)
        self.otp.save(update_fields=["created_at"])

        self.assertTrue(self.otp.is_expired())
        with self.assertRaises(OTPExpiredError):
            self.otp.verify("123456")

    @patch("apps.accounts.models.generate_otp", return_value=654321)
    def test_verify_blocks_after_three_failed_attempts(self, mock_generate_otp):
        self.otp.generate()

        with self.assertRaises(OTPInvalidError):
            self.otp.verify("000000")
        with self.assertRaises(OTPInvalidError):
            self.otp.verify("111111")
        with self.assertRaises(OTPInvalidError):
            self.otp.verify("222222")
        with self.assertRaises(OTPBlockedError):
            self.otp.verify("654321")
        self.assertFalse(self.otp.is_active)
        self.assertIsNotNone(self.otp.blocked_until)
        mock_generate_otp.assert_called_once()

    @patch("apps.accounts.utils.EmailMultiAlternatives")
    def test_send_otp_creates_polished_email_message(self, mock_email):
        send_otp("user@example.com", 123456)

        mock_email.assert_called_once()
        subject = mock_email.call_args.kwargs["subject"]
        text_body = mock_email.call_args.kwargs["body"]
        self.assertEqual(subject, "Welcome to CampusHub!")
        self.assertIn("123456", text_body)

        html_message = mock_email.return_value.attach_alternative.call_args[0][0]
        self.assertIn("<html", html_message.lower())
        self.assertIn("123456", html_message)


# class TestOTPEmailDelivery(TestCase):
#     @patch("apps.accounts.utils.send_mail", side_effect=Exception("SMTP unavailable"))
#     def test_send_otp_does_not_crash_when_email_delivery_fails(self, mock_send_mail):
#         self.assertFalse(send_otp("user@example.com", "123456"))
#         mock_send_mail.assert_called_once()


# class TestVerifyEmailAPIView(TestCase):
#     def setUp(self):
#         self.client = APIClient()
#         self.user = User.objects.create_user(
#             email="verifyapi@example.com",
#             username="verifyapi",
#             password="secret123",
#         )
#         self.otp = EmailVerificationOTP.objects.create(
#             user=self.user, code="initial-code"
#         )

#     def test_verify_endpoint_marks_user_verified_on_correct_code(self):
#         self.otp.generate(code=123456)

#         response = self.client.post(
#             "/api/v1/auth/verify/",
#             {"email": "verifyapi@example.com", "action": "verify", "code": "123456"},
#             format="json",
#         )

#         self.assertEqual(response.status_code, status.HTTP_200_OK)
#         self.user.refresh_from_db()
#         self.assertTrue(self.user.is_verified)

#     def test_verify_endpoint_returns_error_for_invalid_code(self):
#         self.otp.generate(code=123456)

#         response = self.client.post(
#             "/api/v1/auth/verify/",
#             {"email": "verifyapi@example.com", "action": "verify", "code": "000000"},
#             format="json",
#         )

#         self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
#         self.assertIn("error", response.data)


class TestUserRegistrationSerializer(TestCase):
    def test_serializer_creates_user_and_hashes_password(self):
        payload = {
            "email": "newuser@example.com",
            "username": "newuser",
            "first_name": "New",
            "last_name": "User",
            "bio": "hello world",
            "password": "secret123",
        }

        serializer = UserRegistrationSerializer(data=payload)

        self.assertTrue(serializer.is_valid(), serializer.errors)
        user = serializer.save()

        self.assertEqual(user.email, "newuser@example.com")
        self.assertTrue(user.check_password("secret123"))
        self.assertEqual(user.username, "newuser")

    def test_serializer_rejects_duplicate_email_case_insensitively(self):
        User.objects.create_user(
            email="existing@example.com",
            username="existinguser",
            password="secret123",
        )

        serializer = UserRegistrationSerializer(
            data={
                "email": "Existing@Example.com",
                "username": "newuser",
                "password": "secret123",
            }
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("email", serializer.errors)


class TestCreateUserAPIView(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_create_user_endpoint_creates_user(self):
        payload = {
            "email": "apiuser@example.com",
            "username": "apiuser",
            "first_name": "Api",
            "last_name": "User",
            "bio": "created via endpoint",
            "password": "secret123",
        }

        response = self.client.post(
            "/api/v1/auth/register/",
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(User.objects.get().email, "apiuser@example.com")
        self.assertTrue(User.objects.get().check_password("secret123"))
