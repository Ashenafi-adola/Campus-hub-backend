from typing import ClassVar

from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User, UserProfile, UserSettings


class ProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserProfile
        fields: ClassVar[list[str]] = [
            "id",
            "user",
            "bio",
            "avatar",
            "university",
            "first_name",
            "last_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields: ClassVar[list[str]] = [
            "user",
            "created_at",
            "updated_at",
        ]


class UserSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserSettings
        fields: ClassVar[list[str]] = [
            "id",
            "user",
            "email_notifications",
            "push_notifications",
            "theme",
            "language",
        ]
        read_only_fields: ClassVar[list[str]] = ["user"]


class UserRegistrationSerializer(serializers.ModelSerializer):
    # Not User fields; they are stored on the profile.
    first_name = serializers.CharField(
        max_length=150, required=False, allow_blank=True, write_only=True
    )
    last_name = serializers.CharField(
        max_length=150, required=False, allow_blank=True, write_only=True
    )

    class Meta:
        model = User
        fields: ClassVar[list[str]] = [
            "id",
            "username",
            "email",
            "password",
            "first_name",
            "last_name",
        ]
        extra_kwargs: ClassVar[dict] = {
            "password": {"write_only": True, "style": {"input_type": "password"}},
        }

    def validate_email(self, value):
        email = value.strip().lower()

        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("A user with that email already exists.")

        return email

    def validate_username(self, value):
        # CharField already trims whitespace and rejects blanks.
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError(
                "A user with that username already exists."
            )

        return value

    def validate(self, attrs):
        # Run Django's password validators with a throwaway user so the
        # "too similar to username/email" check works.
        candidate = User(username=attrs.get("username"), email=attrs.get("email"))
        try:
            password_validation.validate_password(attrs["password"], candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)}) from exc

        return attrs

    @transaction.atomic
    def create(self, validated_data):
        first_name = validated_data.pop("first_name", "")
        last_name = validated_data.pop("last_name", "")

        # create_user also creates the profile and settings rows.
        user = User.objects.create_user(**validated_data)

        if first_name or last_name:
            # Edit the instance cached on `user.profile` rather than using
            # queryset.update(), which would leave that cached object stale.
            profile = user.profile
            profile.first_name = first_name
            profile.last_name = last_name
            profile.save(update_fields=["first_name", "last_name", "updated_at"])

        return user


class AccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields: ClassVar[list[str]] = [
            "id",
            "username",
            "email",
            "is_verified",
            "created_at",
            "updated_at",
        ]
        read_only_fields: ClassVar[list[str]] = [
            "email",
            "is_verified",
            "created_at",
            "updated_at",
        ]


class CurrentUserSerializer(serializers.ModelSerializer):
    # allow_null: a user without a profile row gets `null` instead of a crash.
    profile = ProfileSerializer(read_only=True, allow_null=True)

    class Meta:
        model = User
        fields: ClassVar[list[str]] = [
            "id",
            "username",
            "is_verified",
            "email",
            "created_at",
            "updated_at",
            "profile",
        ]
        # Nothing here should be writable through this serializer. In
        # particular `is_verified` must never be client-controlled.
        read_only_fields: ClassVar[list[str]] = fields


class PublicUserSerializer(serializers.ModelSerializer):
    profile = ProfileSerializer(read_only=True, allow_null=True)

    class Meta:
        model = User
        fields: ClassVar[list[str]] = [
            "id",
            "username",
            "created_at",
            "updated_at",
            "profile",
        ]
        read_only_fields: ClassVar[list[str]] = fields


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()

    def validate_refresh(self, value):
        try:
            return RefreshToken(value)
        except TokenError as exc:
            raise serializers.ValidationError(
                "That refresh token is invalid or has already expired"
            ) from exc

    def save(self, **kwargs):
        # Requires "rest_framework_simplejwt.token_blacklist" in INSTALLED_APPS.
        self.validated_data["refresh"].blacklist()
