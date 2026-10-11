from typing import ClassVar

from django.contrib.auth import get_user_model
from django.db.transaction import atomic
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError

from .models import (
    EmailVerificationOTP,
    OTPBlockedError,
    OTPExpiredError,
    OTPInvalidError,
)
from .serializers import (
    CurrentUserSerializer,
    LogoutSerializer,
    UserRegistrationSerializer,
)
from .tokens import PasswordResetToken
from .utils import (
    generate_otp,
    send_otp,
    send_password_reset_link,
    successful_password_reset,
)

User = get_user_model()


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


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = LogoutSerializer

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token = serializer.validated_data["refresh"]

        if str(token.payload.get("user_id")) != str(request.user.pk):
            raise PermissionDenied("That refresh token belongs to another account.")

        token.blacklist()
        return Response(status=status.HTTP_205_RESET_CONTENT)


class VerifyEmailAPIView(APIView):
    permission_classes: ClassVar[list[type[BasePermission]]] = [AllowAny]

    def post(self, request, format=None):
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


class RequestPasswordResetView(APIView):
    permission_classes = [AllowAny]

    def post(self, request, format=None):
        email = request.data.get("email")

        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            return Response(
                {"detail": "If the user exists, a reset Link is has been sent."},
                status=status.HTTP_200_OK,
            )
        token = PasswordResetToken.for_user(user)
        send_password_reset_link(email=email, token=token)

        return Response(
            {
                "detail": "Password reset link has been sent",
            },
            status=status.HTTP_200_OK,
        )


class ConfirmPasswordResetView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        token_str = request.data.get("token")
        new_password = request.data.get("new_password")

        if not token_str or not new_password:
            return Response(
                {"detail": "Token and new password are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            token = PasswordResetToken(token_str)
            user_id = token["user_id"]
            user = User.objects.get(id=user_id)

            if token["password_hash"] != user.password[-10:]:
                raise InvalidToken("This token has already been used.")

            user.set_password(new_password)
            user.save()
            successful_password_reset(user.email)
            return Response(
                {"detail": "Password has been reset successfully."},
                status=status.HTTP_200_OK,
            )
        except (TokenError, InvalidToken):
            return Response(
                {"detail": "Invalid or expired token."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except User.DoesNotExist:
            return Response(
                {"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND
            )
