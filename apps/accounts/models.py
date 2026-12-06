from datetime import timedelta
from typing import ClassVar

from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.db import models, transaction
from django.utils import timezone

from apps.accounts.utils import generate_otp


class OTPError(Exception):
    """Base exception for OTP verification failures."""


class OTPInvalidError(OTPError):
    """Raised when the supplied OTP is incorrect."""


class OTPExpiredError(OTPError):
    """Raised when the OTP has expired."""


class OTPBlockedError(OTPError):
    """Raised when the OTP is temporarily blocked after repeated failures."""


class CustomUserManager(BaseUserManager):
    @transaction.atomic
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email field is required")

        email = self.normalize_email(email).lower()

        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)

        # Every user gets a profile and settings row, so code elsewhere can
        # rely on `user.profile` / `user.settings` existing.
        UserProfile.objects.get_or_create(user=user)
        UserSettings.objects.get_or_create(user=user)

        return user

    def create_superuser(self, email, password, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_verified", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True")

        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True")

        return self.create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    username = models.CharField(max_length=150, unique=True)
    is_verified = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = CustomUserManager()
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: ClassVar[list[str]] = ["username"]

    def __str__(self):
        return self.email

    def get_full_name(self):
        # first/last name live on the profile, not on User.
        profile = getattr(self, "profile", None)
        if profile:
            name = f"{profile.first_name} {profile.last_name}".strip()
            if name:
                return name
        return self.username

    def get_short_name(self):
        profile = getattr(self, "profile", None)
        return (profile.first_name if profile else "") or self.username


class UserProfile(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    first_name = models.CharField(max_length=150, blank=True)
    last_name = models.CharField(max_length=150, blank=True)
    bio = models.TextField(blank=True)
    avatar = models.ImageField(upload_to="avatars/", blank=True)
    university = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Profile for {self.user.username}"


class UserSettings(models.Model):
    class Theme(models.TextChoices):
        SYSTEM = "system", "System"
        LIGHT = "light", "Light"
        DARK = "dark", "Dark"

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="settings",
    )
    email_notifications = models.BooleanField(default=True)
    push_notifications = models.BooleanField(default=True)
    theme = models.CharField(
        max_length=10,
        choices=Theme.choices,
        default=Theme.SYSTEM,
    )
    language = models.CharField(max_length=10, default="en")

    def __str__(self):
        return f"Settings for {self.user.email}"


class EmailVerificationOTP(models.Model):
    LIFETIME = timedelta(minutes=15)
    MAX_ATTEMPTS = 3
    BLOCK_DURATION = timedelta(days=1)

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="email_verification",
    )
    code = models.CharField(max_length=255)
    attempts = models.PositiveIntegerField(default=0)
    is_used = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    blocked_until = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Email OTP for {self.user.email}"

    def is_expired(self):
        return timezone.now() > self.created_at + self.LIFETIME

    def generate(self, code=None):
        """Issue a fresh code.

        A blocked user must not be able to clear the block (and the attempt
        counter) just by requesting a new code, so that is refused here.
        """
        now = timezone.now()
        if self.blocked_until and now < self.blocked_until:
            raise OTPBlockedError("Too many failed attempts. Try again later.")

        if code is None:
            code = generate_otp()

        self.code = make_password(str(code))
        self.created_at = now
        self.attempts = 0
        self.is_used = False
        self.is_active = True
        self.blocked_until = None
        self.save()

    def verify(self, raw_otp):
        """Check `raw_otp`, raising an OTPError subclass on failure.

        The row is locked so concurrent guesses can't slip past the attempt
        limit. The checks run (and are saved) inside the transaction, and the
        exception is raised only after it commits. Raising inside it would
        roll back the attempt counter.
        """
        with transaction.atomic():
            otp = type(self).objects.select_for_update().get(pk=self.pk)
            error = otp._check(raw_otp)

        self.refresh_from_db()
        if error is not None:
            raise error
        return True

    def _check(self, raw_otp):
        """Run the checks on a locked row. Returns an error, or None on success."""
        now = timezone.now()

        if not self.is_active:
            if not self.blocked_until:
                return OTPInvalidError("This OTP is no longer valid.")
            if now < self.blocked_until:
                return OTPBlockedError("This OTP is temporarily blocked.")
            # The block has lapsed.
            self.is_active = True
            self.attempts = 0
            self.blocked_until = None
            self.save(update_fields=["is_active", "attempts", "blocked_until"])

        if self.is_used:
            return OTPInvalidError("This OTP has already been used.")

        if self.is_expired():
            return OTPExpiredError("This OTP has expired.")

        self.attempts += 1

        if check_password(str(raw_otp), self.code):
            self.is_used = True
            self.save(update_fields=["attempts", "is_used"])
            return None

        if self.attempts >= self.MAX_ATTEMPTS:
            self.is_active = False
            self.blocked_until = now + self.BLOCK_DURATION
            self.save(update_fields=["attempts", "is_active", "blocked_until"])
            return OTPBlockedError("This OTP is temporarily blocked.")

        self.save(update_fields=["attempts"])
        return OTPInvalidError("The provided OTP is incorrect.")
