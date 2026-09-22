from typing import ClassVar

from django.db.transaction import atomic
from rest_framework import generics
from rest_framework.permissions import AllowAny

from .models import EmailVerificationOTP, User
from .serializers import UserRegistrationSerializer


class CreateUserAPIView(generics.CreateAPIView):
    serializer_class = UserRegistrationSerializer
    queryset = User.objects.all()
    permission_classes: ClassVar[list[bool]] = [AllowAny]

    def perform_create(self, serializer):
        with atomic():
            user = serializer.save()
            otp = EmailVerificationOTP(user=user)
            otp.generate()
