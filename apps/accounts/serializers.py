from typing import ClassVar

from rest_framework import serializers

from .models import User


class UserRegistrationSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields: ClassVar[list[str]] = [
            "id",
            "email",
            "username",
            "first_name",
            "last_name",
            "bio",
            "avatar",
            "password",
        ]

        extra_kwargs: ClassVar[dict] = {"password": {"write_only": True}}

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)
