from datetime import timedelta
from typing import ClassVar

from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.db import models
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
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email field is required")

        email = self.normalize_email(email)

        user = self.model(email=email, **extra_fields)

        user.set_password(password)
        user.save(using=self._db)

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
    username = models.CharField(unique=True)
    first_name = models.CharField(max_length=150, blank=True, null=True)
    last_name = models.CharField(max_length=150, blank=True, null=True)

    bio = models.TextField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    avatar = models.ImageField(upload_to="avatars/", blank=True, null=True)

    is_verified = models.BooleanField(default=False)
    is_staff = models.BooleanField(
        default=False,
    )
    is_active = models.BooleanField(
        default=True,
    )

    objects = CustomUserManager()
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: ClassVar[list[str]] = ["username"]

    def __str__(self):
        return self.email

    @property
    def get_full_name(self):
        return f"{self.first_name} {self.last_name}"


class EmailVerificationOTP(models.Model):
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
    blocked_until = models.DateTimeField(
        null=True,
        blank=True,
    )

    def is_expired(self):
        return timezone.now() > self.created_at + timedelta(minutes=15)

    def generate(self, code=None):
        if code is None:
            code = generate_otp()

        self.code = make_password(str(code))
        self.created_at = timezone.now()
        self.attempts = 0
        self.is_used = False
        self.is_active = True
        self.blocked_until = None
        self.save()

    def verify(self, raw_otp):
        now = timezone.now()

        if self.is_used:
            raise OTPInvalidError("This OTP has already been used.")

        if not self.is_active:
            if self.blocked_until and now < self.blocked_until:
                raise OTPBlockedError("This OTP is temporarily blocked.")
            self.is_active = True
            self.attempts = 0
            self.blocked_until = None
            self.save(
                update_fields=[
                    "is_active",
                    "attempts",
                    "blocked_until",
                ]
            )

        if self.is_expired():
            raise OTPExpiredError("This OTP has expired.")

        if self.attempts >= 3:
            self.is_active = False
            self.blocked_until = now + timedelta(days=1)
            self.save(
                update_fields=[
                    "is_active",
                    "blocked_until",
                ]
            )
            raise OTPBlockedError("This OTP is temporarily blocked.")

        self.attempts += 1
        self.save(update_fields=["attempts"])

        if not check_password(str(raw_otp), self.code):
            raise OTPInvalidError("The provided OTP is incorrect.")

        self.is_used = True
        self.save(update_fields=["is_used"])
        return True
