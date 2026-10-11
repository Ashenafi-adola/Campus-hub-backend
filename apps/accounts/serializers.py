from typing import ClassVar

from rest_framework import serializers
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User


class UserRegistrationSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields: ClassVar[list[str]] = [
            "id",
            "first_name",
            "last_name",
            "username",
            "email",
            "password",
        ]

        extra_kwargs: ClassVar[dict] = {
            "password": {"write_only": True},
            "username": {"required": True, "allow_blank": False},
        }

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)

    def validate_email(self, value):
        normalized_email = value.strip().lower()

        if User.objects.filter(email__iexact=normalized_email).exists():
            raise serializers.ValidationError("A user with that email already exists.")

        return normalized_email

    def validate_username(self, value):
        normalized_username = value.strip()

        if not normalized_username:
            raise serializers.ValidationError("This field may not be blank.")

        if User.objects.filter(username__iexact=normalized_username).exists():
            raise serializers.ValidationError(
                "A user with that username already exists."
            )

        return normalized_username


class CurrentUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "is_verified",
            "avatar",
        ]


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()

    def validate_refresh(self, value):
        try:
            return RefreshToken(value)
        except TokenError as exc:
            raise serializers.ValidationError(
                "That refresh token is invalid or has already expired"
            ) from exc
