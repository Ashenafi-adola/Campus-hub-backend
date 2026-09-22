from typing import ClassVar

from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.contrib.auth.hashers import check_password, make_password
from django.db import models
from django.utils import timezone
from datetime import timedelta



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
    username = models.CharField(unique=True, null=True)
    first_name = models.CharField(max_length=150, blank=True)
    last_name = models.CharField(max_length=150, blank=True)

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
    REQUIRED_FIELDS: ClassVar[list[str]] = []

    def __str__(self):
        return self.email

    @property
    def get_full_name(self):
        return f"{self.first_name} {self.last_name}"

class EmailVerificationOTP(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    attempts = models.PositiveIntegerField(default=1)
    is_used = models.BooleanField(default=False)
    code = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)
    blocked_until = models.DateTimeField(null=True)

    def is_expired(self):
        return timezone.now() - self.created_at > timedelta(minutes=15)

    def create(self):
        from .utils import generate_otp
        if self.is_active:
            self.code = make_password(str(generate_otp()))
            self.save()
        elif timezone.now() > self.blocked_until:
            self.is_active = True
            self.code = make_password(str(generate_otp()))
            self.save()
        else:
            raise Exception(f"this email is blocked untill {self.blocked_until}")

    def verify(self, raw_otp):
        if self.is_active:
            if self.is_expired():
                return False
            if self.attempts > 3:
                self.is_active = False
                self.blocked_until = timezone.now() + timedelta(days=1)
                self.save(update_fields=["is_active", "blocked_until"])
                return False
            self.attempts += 1
            self.save(update_fields=["attempts"])
            if check_password(str(raw_otp), self.code):
                self.is_used = True
                self.save(update_fields=["is_used"])
                return True
            return False
        else:
            if self.blocked_until < timezone.now():
                self.attempts = 0
                self.is_active = True
                self.save(update_fields=["is_active", "attempts"])
                self.verify(raw_otp)
            return False