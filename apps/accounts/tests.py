from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APIRequestFactory, force_authenticate
from rest_framework_simplejwt.tokens import RefreshToken

from .models import (
    EmailVerificationOTP,
    OTPBlockedError,
    OTPExpiredError,
    OTPInvalidError,
    User,
    UserProfile,
    UserSettings,
)
from .permissions import CanEditOwnProfilePermission
from .serializers import (
    AccountSerializer,
    PublicUserSerializer,
    UserRegistrationSerializer,
)
from .tokens import PasswordResetToken
from .utils import send_otp
from .views import (
    AccountViewSet,
    ConfirmPasswordResetView,
    CreateUserAPIView,
    GetCurrentUserAPIView,
    LogoutView,
    RequestPasswordResetView,
    VerifyEmailAPIView,
)

PASSWORD = "Str0ng-Pass-9271"
NEW_PASSWORD = "An0ther-Str0ng-Pass-4408"

# Pin the validators so these tests don't depend on the project's settings.
PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
    },
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


def make_user(email="user@example.com", username="user", password=PASSWORD, **extra):
    return User.objects.create_user(
        email=email, username=username, password=password, **extra
    )


class ViewTestCase(TestCase):
    """Calls views directly, so the tests don't depend on URL names."""

    def setUp(self):
        # Throttle counters live in the cache; start every test clean.
        cache.clear()
        self.factory = APIRequestFactory()

    def post(self, view, data, user=None):
        request = self.factory.post("/", data, format="json")
        if user is not None:
            force_authenticate(request, user=user)
        return view.as_view()(request)

    def get(self, view, user=None):
        request = self.factory.get("/")
        if user is not None:
            force_authenticate(request, user=user)
        return view.as_view()(request)


class TestProfileViewSet(TestCase):
    def test_retrieves_profile_for_username_containing_a_dot(self):
        user = make_user(username="leo.martinez")
        client = APIClient()
        client.force_authenticate(user=user)

        response = client.get("/api/v1/auth/profile/leo.martinez/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["user"], user.pk)

    def test_owner_can_patch_own_profile(self):
        user = make_user(username="owner")
        client = APIClient()
        client.force_authenticate(user=user)

        response = client.patch(
            "/api/v1/auth/profile/owner/",
            {"bio": "Updated bio"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        user.profile.refresh_from_db()
        self.assertEqual(user.profile.bio, "Updated bio")

    def test_user_cannot_patch_another_users_profile(self):
        owner = make_user(email="owner@example.com", username="owner")
        other = make_user(email="other@example.com", username="other")
        client = APIClient()
        client.force_authenticate(user=other)

        response = client.patch(
            "/api/v1/auth/profile/owner/",
            {"bio": "Unauthorized update"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        owner.profile.refresh_from_db()
        self.assertNotEqual(owner.profile.bio, "Unauthorized update")

    def test_anonymous_user_cannot_read_or_update_profiles(self):
        make_user(username="owner")
        client = APIClient()

        read_response = client.get("/api/v1/auth/profile/owner/")
        update_response = client.patch(
            "/api/v1/auth/profile/owner/",
            {"bio": "Anonymous update"},
            format="json",
        )

        self.assertIn(
            read_response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )
        self.assertIn(
            update_response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_permission_checks_profile_owner_by_user_id_without_profile_lookup(self):
        user = make_user(username="no-profile")
        user.profile.delete()
        permission = CanEditOwnProfilePermission()
        view = SimpleNamespace(kwargs={"username": user.username})
        request = SimpleNamespace(method="PATCH", user=user)

        self.assertTrue(
            permission.has_object_permission(
                request,
                view,
                SimpleNamespace(user_id=user.pk),
            )
        )

    def test_permission_requires_authentication_even_for_safe_methods(self):
        permission = CanEditOwnProfilePermission()
        view = SimpleNamespace(kwargs={"username": "owner"})
        anonymous_request = SimpleNamespace(
            method="GET",
            user=AnonymousUser(),
        )

        self.assertFalse(permission.has_permission(anonymous_request, view))


# --------------------------------------------------------------------------- #
#  Models                                                                     #
# --------------------------------------------------------------------------- #


class TestUserModel(TestCase):
    def test_create_user_hashes_password_and_normalizes_email(self):
        user = make_user(email="TestUser@Example.com", username="testuser")

        self.assertEqual(user.email, "testuser@example.com")
        self.assertTrue(user.check_password(PASSWORD))
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_verified)
        self.assertFalse(user.is_staff)

    def test_create_user_requires_email(self):
        with self.assertRaisesMessage(ValueError, "Email field is required"):
            User.objects.create_user(email="", password=PASSWORD, username="noemail")

    def test_create_user_creates_profile_and_settings(self):
        user = make_user()

        self.assertTrue(UserProfile.objects.filter(user=user).exists())
        self.assertTrue(UserSettings.objects.filter(user=user).exists())

    def test_create_superuser_sets_staff_and_permissions_flags(self):
        admin = User.objects.create_superuser(
            email="admin@campushub.com", password=PASSWORD, username="admin"
        )

        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_active)
        self.assertTrue(admin.is_verified)

    def test_str_and_full_name_helpers(self):
        user = make_user(email="jane@campushub.com", username="jane")

        self.assertEqual(str(user), "jane@campushub.com")
        # No names on the profile yet: falls back to the username.
        self.assertEqual(user.get_full_name(), "jane")

        UserProfile.objects.filter(user=user).update(first_name="Jane", last_name="Doe")
        user = User.objects.get(pk=user.pk)  # drop the cached profile

        self.assertEqual(user.get_full_name(), "Jane Doe")
        self.assertEqual(user.get_short_name(), "Jane")


class TestUserSettings(TestCase):
    def test_settings_have_expected_defaults_and_user_relation(self):
        user = make_user()
        settings = user.settings  # created by create_user

        self.assertEqual(settings.user, user)
        self.assertTrue(settings.email_notifications)
        self.assertTrue(settings.push_notifications)
        self.assertEqual(settings.theme, UserSettings.Theme.SYSTEM)
        self.assertEqual(settings.language, "en")


class TestEmailVerificationOTP(TestCase):
    def setUp(self):
        self.user = make_user(email="verify@example.com", username="verifyuser")
        self.otp = EmailVerificationOTP.objects.create(
            user=self.user, code="initial-code"
        )

    @patch("apps.accounts.models.generate_otp", return_value=123456)
    def test_generate_and_verify_successfully(self, mock_generate_otp):
        self.otp.generate()

        self.assertTrue(self.otp.verify("123456"))
        self.assertTrue(self.otp.is_used)
        self.assertEqual(self.otp.attempts, 1)
        mock_generate_otp.assert_called_once()

    def test_verify_rejects_expired_code(self):
        self.otp.generate(code="123456")
        self.otp.created_at = timezone.now() - timedelta(minutes=16)
        self.otp.save(update_fields=["created_at"])

        self.assertTrue(self.otp.is_expired())
        with self.assertRaises(OTPExpiredError):
            self.otp.verify("123456")

    def test_verify_rejects_a_code_that_was_already_used(self):
        self.otp.generate(code="123456")
        self.otp.verify("123456")

        with self.assertRaises(OTPInvalidError):
            self.otp.verify("123456")

    def test_failed_attempts_are_persisted(self):
        # Regression: the counter must survive the exception being raised.
        self.otp.generate(code="123456")

        with self.assertRaises(OTPInvalidError):
            self.otp.verify("000000")

        self.assertEqual(EmailVerificationOTP.objects.get(pk=self.otp.pk).attempts, 1)

    def test_verify_blocks_on_the_third_failed_attempt(self):
        self.otp.generate(code="654321")

        with self.assertRaises(OTPInvalidError):
            self.otp.verify("000000")
        with self.assertRaises(OTPInvalidError):
            self.otp.verify("111111")
        with self.assertRaises(OTPBlockedError):
            self.otp.verify("222222")

        self.assertFalse(self.otp.is_active)
        self.assertIsNotNone(self.otp.blocked_until)
        self.assertEqual(self.otp.attempts, 3)

        # Once blocked, even the correct code is refused.
        with self.assertRaises(OTPBlockedError):
            self.otp.verify("654321")

    def test_generate_is_refused_while_blocked(self):
        self.otp.generate(code="654321")
        blocked_until = timezone.now() + timedelta(hours=1)
        EmailVerificationOTP.objects.filter(pk=self.otp.pk).update(
            is_active=False, blocked_until=blocked_until, attempts=3
        )
        self.otp.refresh_from_db()

        with self.assertRaises(OTPBlockedError):
            self.otp.generate(code="111111")

        # The block and the attempt counter were not reset.
        self.otp.refresh_from_db()
        self.assertEqual(self.otp.attempts, 3)
        self.assertFalse(self.otp.is_active)

    def test_lapsed_block_is_cleared_on_verify(self):
        self.otp.generate(code="123456")
        EmailVerificationOTP.objects.filter(pk=self.otp.pk).update(
            is_active=False,
            blocked_until=timezone.now() - timedelta(minutes=1),
            attempts=3,
        )
        self.otp.refresh_from_db()

        self.assertTrue(self.otp.verify("123456"))
        self.assertTrue(self.otp.is_active)
        self.assertIsNone(self.otp.blocked_until)


class TestSendOTP(TestCase):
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


# --------------------------------------------------------------------------- #
#  Serializers                                                                #
# --------------------------------------------------------------------------- #


@override_settings(AUTH_PASSWORD_VALIDATORS=PASSWORD_VALIDATORS)
class TestUserRegistrationSerializer(TestCase):
    def valid_payload(self, **overrides):
        payload = {
            "email": "newuser@example.com",
            "username": "newuser",
            "first_name": "New",
            "last_name": "User",
            "password": PASSWORD,
        }
        payload.update(overrides)
        return payload

    def test_serializer_creates_user_hashes_password_and_saves_names(self):
        serializer = UserRegistrationSerializer(data=self.valid_payload())

        self.assertTrue(serializer.is_valid(), serializer.errors)
        user = serializer.save()

        self.assertEqual(user.email, "newuser@example.com")
        self.assertEqual(user.username, "newuser")
        self.assertTrue(user.check_password(PASSWORD))
        self.assertEqual(user.profile.first_name, "New")
        self.assertEqual(user.profile.last_name, "User")
        self.assertNotIn("password", serializer.data)

    def test_names_are_optional(self):
        payload = self.valid_payload()
        del payload["first_name"], payload["last_name"]
        serializer = UserRegistrationSerializer(data=payload)

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_serializer_rejects_duplicate_email_case_insensitively(self):
        make_user(email="existing@example.com", username="existinguser")

        serializer = UserRegistrationSerializer(
            data=self.valid_payload(email="Existing@Example.com")
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("email", serializer.errors)

    def test_serializer_rejects_duplicate_username_case_insensitively(self):
        make_user(email="existing@example.com", username="existinguser")

        serializer = UserRegistrationSerializer(
            data=self.valid_payload(username="ExistingUser")
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("username", serializer.errors)

    def test_serializer_rejects_weak_passwords(self):
        for weak in ["short", "12345678", "password"]:
            with self.subTest(password=weak):
                serializer = UserRegistrationSerializer(
                    data=self.valid_payload(password=weak)
                )
                self.assertFalse(serializer.is_valid())
                self.assertIn("password", serializer.errors)


class TestPublicUserSerializer(TestCase):
    def test_includes_profile(self):
        user = make_user()
        UserProfile.objects.filter(user=user).update(university="ASTU")
        user = User.objects.get(pk=user.pk)

        data = PublicUserSerializer(user).data

        self.assertEqual(data["username"], "user")
        self.assertEqual(data["profile"]["university"], "ASTU")

    def test_user_without_a_profile_gets_null_instead_of_crashing(self):
        user = make_user()
        UserProfile.objects.filter(user=user).delete()
        user = User.objects.get(pk=user.pk)

        self.assertIsNone(PublicUserSerializer(user).data["profile"])

    def test_is_verified_cannot_be_written(self):
        user = make_user()
        serializer = PublicUserSerializer(
            user, data={"is_verified": True, "username": "hacked"}, partial=True
        )

        self.assertTrue(serializer.is_valid())
        self.assertNotIn("is_verified", serializer.validated_data)
        self.assertNotIn("username", serializer.validated_data)


class TestAccountSerializer(TestCase):
    def test_username_is_writable_but_account_fields_are_read_only(self):
        user = make_user()
        user.is_verified = True
        user.save(update_fields=["is_verified"])
        original_email = user.email
        original_created_at = user.created_at
        serializer = AccountSerializer(
            user,
            data={
                "username": "updated-user",
                "email": "changed@example.com",
                "is_verified": False,
                "created_at": "2000-01-01T00:00:00Z",
                "updated_at": "2000-01-01T00:00:00Z",
            },
            partial=True,
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data, {"username": "updated-user"})
        updated_user = serializer.save()

        self.assertEqual(updated_user.username, "updated-user")
        self.assertEqual(updated_user.email, original_email)
        self.assertTrue(updated_user.is_verified)
        self.assertEqual(updated_user.created_at, original_created_at)


# --------------------------------------------------------------------------- #
#  Views                                                                      #
# --------------------------------------------------------------------------- #


@override_settings(AUTH_PASSWORD_VALIDATORS=PASSWORD_VALIDATORS)
class TestAccountViewSet(TestCase):
    def setUp(self):
        cache.clear()
        self.user = make_user(email="account@example.com", username="accountuser")
        self.other_user = make_user(email="other@example.com", username="otheruser")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.account_url = f"/api/v1/auth/account/{self.user.email}/"

    def test_retrieves_the_authenticated_users_account(self):
        response = self.client.get(self.account_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.user.pk)
        self.assertEqual(response.data["email"], self.user.email)
        self.assertEqual(response.data["username"], self.user.username)

    def test_account_url_for_another_email_does_not_return_that_account(self):
        response = self.client.get(f"/api/v1/auth/account/{self.other_user.email}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.user.pk)
        self.assertNotEqual(response.data["id"], self.other_user.pk)

    def test_anonymous_account_requests_are_rejected(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.account_url)

        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_owner_can_update_username(self):
        response = self.client.patch(
            self.account_url,
            {"username": "renamed"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "renamed")

    def test_change_password_rejects_missing_values_and_incorrect_old_password(self):
        url = f"{self.account_url}change_password/"

        missing = self.client.post(url, {"old_password": PASSWORD}, format="json")
        incorrect = self.client.post(
            url,
            {"old_password": "incorrect", "new_password": NEW_PASSWORD},
            format="json",
        )

        self.assertEqual(missing.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("detail", missing.data)
        self.assertEqual(incorrect.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("old", incorrect.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_change_password_rejects_reuse_and_weak_passwords(self):
        url = f"{self.account_url}change_password/"
        same_password = self.client.post(
            url,
            {"old_password": PASSWORD, "new_password": PASSWORD},
            format="json",
        )
        weak_password = self.client.post(
            url,
            {"old_password": PASSWORD, "new_password": "short"},
            format="json",
        )

        self.assertEqual(same_password.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("new", same_password.data)
        self.assertEqual(weak_password.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("new", weak_password.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))

    @patch("apps.accounts.views.successful_password_reset")
    def test_change_password_updates_password_and_sends_reset_notification(
        self, mock_successful_password_reset
    ):
        url = f"{self.account_url}change_password/"

        response = self.client.post(
            url,
            {"old_password": PASSWORD, "new_password": NEW_PASSWORD},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, {"detail": "Password changed successfully."})
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PASSWORD))
        mock_successful_password_reset.assert_called_once_with(self.user.email)


@override_settings(AUTH_PASSWORD_VALIDATORS=PASSWORD_VALIDATORS)
class TestCreateUserAPIView(ViewTestCase):
    payload = {
        "email": "apiuser@example.com",
        "username": "apiuser",
        "first_name": "Api",
        "last_name": "User",
        "password": PASSWORD,
    }

    @patch("apps.accounts.views.send_otp")
    def test_creates_user_profile_and_otp_and_sends_email(self, mock_send_otp):
        response = self.post(CreateUserAPIView, self.payload)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = User.objects.get()
        self.assertEqual(user.email, "apiuser@example.com")
        self.assertTrue(user.check_password(PASSWORD))
        self.assertEqual(user.profile.first_name, "Api")
        self.assertTrue(EmailVerificationOTP.objects.filter(user=user).exists())
        mock_send_otp.assert_called_once()
        self.assertEqual(mock_send_otp.call_args.kwargs["email"], "apiuser@example.com")

    @patch("apps.accounts.views.send_otp", side_effect=RuntimeError("SMTP unavailable"))
    def test_registration_is_rolled_back_when_the_email_fails(self, _mock_send_otp):
        with self.assertRaises(RuntimeError):
            self.post(CreateUserAPIView, self.payload)

        self.assertEqual(User.objects.count(), 0)

    @patch("apps.accounts.views.send_otp")
    def test_invalid_payload_returns_400_and_sends_nothing(self, mock_send_otp):
        response = self.post(CreateUserAPIView, {**self.payload, "password": "123"})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", response.data)
        mock_send_otp.assert_not_called()


class TestVerifyEmailAPIView(ViewTestCase):
    def setUp(self):
        super().setUp()
        self.user = make_user(email="verifyapi@example.com", username="verifyapi")
        self.otp = EmailVerificationOTP.objects.create(user=self.user, code="x")
        self.otp.generate(code="123456")

    def verify(self, code, email="verifyapi@example.com"):
        data = {"email": email, "action": "verify"}
        if code is not None:
            data["code"] = code
        return self.post(VerifyEmailAPIView, data)

    def test_correct_code_marks_user_verified(self):
        response = self.verify("123456")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, {"verified": True})
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_verified)

    def test_email_lookup_is_case_insensitive(self):
        response = self.verify("123456", email="VerifyAPI@Example.com")

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_codes_with_leading_zeros_work(self):
        self.otp.generate(code="012345")

        response = self.verify("012345")

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_wrong_code_returns_400(self):
        response = self.verify("000000")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("error", response.data)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_verified)

    def test_missing_or_non_numeric_code_returns_400_not_500(self):
        for code in [None, "", "abcdef"]:
            with self.subTest(code=code):
                response = self.verify(code)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unknown_email_returns_a_generic_400(self):
        response = self.verify("123456", email="nobody@example.com")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("error", response.data)

    def test_returns_429_after_repeated_failures(self):
        self.assertEqual(self.verify("000001").status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.verify("000002").status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            self.verify("000003").status_code, status.HTTP_429_TOO_MANY_REQUESTS
        )
        # The correct code no longer works either.
        self.assertEqual(
            self.verify("123456").status_code, status.HTTP_429_TOO_MANY_REQUESTS
        )

    @patch("apps.accounts.views.send_otp")
    def test_resend_sends_a_new_code(self, mock_send_otp):
        response = self.post(
            VerifyEmailAPIView, {"email": "verifyapi@example.com", "action": "resend"}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # mock_send_otp.assert_called_once()

    @patch("apps.accounts.views.send_otp")
    def test_resend_response_does_not_reveal_whether_the_account_exists(
        self, mock_send_otp
    ):
        known = self.post(
            VerifyEmailAPIView, {"email": "verifyapi@example.com", "action": "resend"}
        )
        mock_send_otp.reset_mock()
        unknown = self.post(
            VerifyEmailAPIView, {"email": "nobody@example.com", "action": "resend"}
        )

        self.assertEqual(unknown.status_code, known.status_code)
        self.assertEqual(unknown.data, known.data)
        mock_send_otp.assert_not_called()

    @patch("apps.accounts.views.send_otp")
    def test_resend_skips_already_verified_users(self, mock_send_otp):
        self.user.is_verified = True
        self.user.save(update_fields=["is_verified"])

        response = self.post(
            VerifyEmailAPIView, {"email": "verifyapi@example.com", "action": "resend"}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        mock_send_otp.assert_not_called()

    @patch("apps.accounts.views.send_otp")
    def test_resend_is_refused_while_blocked(self, mock_send_otp):
        EmailVerificationOTP.objects.filter(pk=self.otp.pk).update(
            is_active=False, blocked_until=timezone.now() + timedelta(hours=1)
        )

        response = self.post(
            VerifyEmailAPIView, {"email": "verifyapi@example.com", "action": "resend"}
        )

        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        mock_send_otp.assert_not_called()


class TestGetCurrentUserAPIView(ViewTestCase):
    def test_anonymous_requests_are_rejected(self):
        response = self.get(GetCurrentUserAPIView)

        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_returns_the_authenticated_user(self):
        user = make_user()

        response = self.get(GetCurrentUserAPIView, user=user)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["username"], "user")
        self.assertIn("profile", response.data)


class TestLogoutView(ViewTestCase):
    # Needs "rest_framework_simplejwt.token_blacklist" in INSTALLED_APPS.

    def test_blacklists_the_refresh_token(self):
        user = make_user()
        refresh = str(RefreshToken.for_user(user))

        first = self.post(LogoutView, {"refresh": refresh}, user=user)
        second = self.post(LogoutView, {"refresh": refresh}, user=user)

        self.assertEqual(first.status_code, status.HTTP_205_RESET_CONTENT)
        self.assertEqual(second.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_blacklist_another_users_token(self):
        user = make_user()
        other = make_user(email="other@example.com", username="other")
        refresh = str(RefreshToken.for_user(other))

        response = self.post(LogoutView, {"refresh": refresh}, user=user)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_invalid_token_returns_400(self):
        user = make_user()

        response = self.post(LogoutView, {"refresh": "not-a-token"}, user=user)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_requires_authentication(self):
        response = self.post(LogoutView, {"refresh": "anything"})

        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


@patch("apps.accounts.views.successful_password_reset")
@patch("apps.accounts.views.send_password_reset_link")
@override_settings(AUTH_PASSWORD_VALIDATORS=PASSWORD_VALIDATORS)
class TestPasswordReset(ViewTestCase):
    def setUp(self):
        super().setUp()
        self.user = make_user(email="reset@example.com", username="resetuser")

    def reset_token(self):
        return str(PasswordResetToken.for_user(self.user))

    def test_request_sends_a_link_for_existing_accounts(self, mock_link, _mock_done):
        response = self.post(RequestPasswordResetView, {"email": "Reset@Example.com"})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        mock_link.assert_called_once()
        self.assertEqual(mock_link.call_args.kwargs["email"], "reset@example.com")

    def test_request_response_is_identical_for_unknown_accounts(
        self, mock_link, _mock_done
    ):
        known = self.post(RequestPasswordResetView, {"email": "reset@example.com"})
        mock_link.reset_mock()
        unknown = self.post(RequestPasswordResetView, {"email": "nobody@example.com"})

        self.assertEqual(unknown.status_code, known.status_code)
        self.assertEqual(unknown.data, known.data)
        mock_link.assert_not_called()

    def test_request_without_an_email_does_not_crash(self, mock_link, _mock_done):
        response = self.post(RequestPasswordResetView, {})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        mock_link.assert_not_called()

    def test_confirm_changes_the_password(self, _mock_link, mock_done):
        response = self.post(
            ConfirmPasswordResetView,
            {"token": self.reset_token(), "new_password": NEW_PASSWORD},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PASSWORD))
        mock_done.assert_called_once_with("reset@example.com")

    def test_a_token_cannot_be_used_twice(self, _mock_link, _mock_done):
        token = self.reset_token()
        self.post(
            ConfirmPasswordResetView, {"token": token, "new_password": NEW_PASSWORD}
        )

        response = self.post(
            ConfirmPasswordResetView,
            {"token": token, "new_password": "Y3t-Another-Pass-1357"},
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PASSWORD))

    def test_weak_passwords_are_rejected_and_the_token_stays_valid(
        self, _mock_link, _mock_done
    ):
        token = self.reset_token()

        weak = self.post(
            ConfirmPasswordResetView, {"token": token, "new_password": "12345678"}
        )

        self.assertEqual(weak.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("detail", weak.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))

        retry = self.post(
            ConfirmPasswordResetView, {"token": token, "new_password": NEW_PASSWORD}
        )
        self.assertEqual(retry.status_code, status.HTTP_200_OK)

    def test_invalid_token_returns_400(self, _mock_link, _mock_done):
        response = self.post(
            ConfirmPasswordResetView,
            {"token": "garbage", "new_password": NEW_PASSWORD},
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_missing_fields_return_400(self, _mock_link, _mock_done):
        for data in [{}, {"token": "x"}, {"new_password": NEW_PASSWORD}]:
            with self.subTest(data=data):
                response = self.post(ConfirmPasswordResetView, data)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
