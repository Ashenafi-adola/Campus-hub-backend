from typing import ClassVar

from django.db.transaction import atomic
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    EmailVerificationOTP,
    OTPBlockedError,
    OTPExpiredError,
    OTPInvalidError,
    User,
)
from .serializers import CurrentUserSerializer, UserRegistrationSerializer
from .utils import generate_otp, send_otp


class CreateUserAPIView(generics.CreateAPIView):
    serializer_class = UserRegistrationSerializer
    queryset = User.objects.all()
    permission_classes: ClassVar[list[type[BasePermission]]] = [AllowAny]

    def perform_create(self, serializer):
        with atomic():
            user = serializer.save()
            otp = EmailVerificationOTP(user=user)
            code = generate_otp()
            otp.generate(code=code)
            send_otp(email=user.email, code=code)


class VerifyEmailAPIView(APIView):
    permission_classes: ClassVar[list[type[BasePermission]]] = [AllowAny]

    def post(self, request, format=None):
        print(request.data)
        email = request.data.get("email")
        user = User.objects.filter(email=email).first()

        if not user:
            return Response(
                {"error": "User not found."}, status=status.HTTP_404_NOT_FOUND
            )

        verification = EmailVerificationOTP.objects.filter(user=user).first()

        if not verification:
            return Response(
                {"error": "Verification record not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        action = request.data.get("action")

        if action == "verify":
            code = int(request.data.get("code"))

            try:
                verification.verify(code)
            except OTPExpiredError as exc:
                return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
            except OTPBlockedError as exc:
                return Response(
                    {"error": str(exc)}, status=status.HTTP_429_TOO_MANY_REQUESTS
                )
            except OTPInvalidError as exc:
                return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

            user.is_verified = True
            user.save(update_fields=["is_verified"])
            return Response({"verified": True}, status=status.HTTP_200_OK)

        code = generate_otp()
        verification.generate(code=code)
        send_otp(user.email, code=code)
        return Response(
            {"message": "OTP sent successfully."}, status=status.HTTP_200_OK
        )


class GetCurrentUserAPIView(generics.RetrieveAPIView):
    serializer_class = CurrentUserSerializer
    permission_classes = [AllowAny]
    queryset = User.objects.all()

    def get_object(self):
        return self.request.user
