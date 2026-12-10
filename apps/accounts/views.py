from typing import ClassVar

from rest_framework.decorators import action
from django.contrib.auth import get_user_model
from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.transaction import atomic
from django.shortcuts import get_object_or_404
from django.utils.crypto import constant_time_compare
from rest_framework import generics, status, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError

from .models import (
    EmailVerificationOTP,
    OTPBlockedError,
    OTPExpiredError,
    OTPInvalidError,
    UserProfile,
)
from .permissions import CanEditOwnProfilePermission, IsAccountOwner
from .serializers import (
    AccountSerializer,
    CurrentUserSerializer,
    LogoutSerializer,
    ProfileSerializer,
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

# Same text whether or not the account exists, so these endpoints can't be
# used to find out which emails are registered.
OTP_SENT_MESSAGE = "If the account exists, a verification code has been sent."
RESET_SENT_MESSAGE = "If the account exists, a password reset link has been sent."
INVALID_VERIFICATION_MESSAGE = "Invalid email or verification code."
INVALID_RESET_TOKEN_MESSAGE = "Invalid or expired token."


class CreateUserAPIView(generics.CreateAPIView):
    serializer_class = UserRegistrationSerializer
    queryset = User.objects.all()
    permission_classes: ClassVar[list[type[BasePermission]]] = [AllowAny]

    def perform_create(self, serializer):
        # If sending the email fails, the whole registration rolls back.
        with atomic():
            user = serializer.save()
            code = generate_otp()
            EmailVerificationOTP(user=user).generate(code=code)
            send_otp(email=user.email, code=code)


class AccountViewSet(viewsets.ModelViewSet):
    serializer_class = AccountSerializer
    queryset = User.objects.all()
    permission_classes: ClassVar[list[type[BasePermission]]] = [IsAccountOwner]
    lookup_field = "email"
    lookup_value_regex = r"[^/]+"
    http_method_names = ["get", "put", "patch", "delete", "post"]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "change_password"

    def get_object(self):
        return self.request.user

    @action(detail=True, methods=["post"])
    def change_password(self, request, email=None):
        old_password = request.data.get("old_password")
        new_password = request.data.get("new_password")
        user = request.user

        if (
            not isinstance(old_password, str)
            or not isinstance(new_password, str)
            or not old_password
            or not new_password
        ):
            return Response(
                {"detail": "Old and new passwords are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not user.check_password(old_password):
            message = "Your current password is incorrect."
            return Response(
                {"detail": message, "old": [message]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if old_password == new_password:
            message = "The new password must be different from the current one."
            return Response(
                {"detail": message, "new": [message]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            password_validation.validate_password(new_password, user)
        except DjangoValidationError as exc:
            messages = list(exc.messages)  # `.message` doesn't exist on list errors
            return Response(
                {"detail": messages[0], "new": messages},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user.set_password(new_password)
        user.save(update_fields=["password"])
        successful_password_reset(user.email)
        return Response(
            {"detail": "Password changed successfully."},
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    permission_classes: ClassVar[list[type[BasePermission]]] = [IsAuthenticated]

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token = serializer.validated_data["refresh"]

        if str(token.payload.get("user_id")) != str(request.user.pk):
            raise PermissionDenied("That refresh token belongs to another account.")

        serializer.save()  # blacklists the token
        return Response(status=status.HTTP_205_RESET_CONTENT)


class VerifyEmailAPIView(APIView):
    """Verify an emailed OTP (`action="verify"`), or send a new one (anything else).

    Errors are returned as responses, not raised, so this also works with
    ATOMIC_REQUESTS: the attempt counter is never rolled back.
    """

    permission_classes: ClassVar[list[type[BasePermission]]] = [AllowAny]
    throttle_classes: ClassVar[list] = [ScopedRateThrottle]
    throttle_scope = "email_verification"

    def post(self, request, format=None):
        email = str(request.data.get("email") or "").strip()
        user = User.objects.filter(email__iexact=email).first() if email else None

        if request.data.get("action") == "verify":
            return self._verify(request, user)
        return self._resend(user)

    def _verify(self, request, user):
        code = str(request.data.get("code") or "").strip()
        if not code:
            return Response(
                {"error": "A verification code is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        verification = (
            EmailVerificationOTP.objects.filter(user=user).first() if user else None
        )
        if verification is None:
            return Response(
                {"error": INVALID_VERIFICATION_MESSAGE},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Keep the code as a string: int() would crash on bad input and drop
        # leading zeros.
        try:
            verification.verify(code)
        except OTPBlockedError as exc:
            return Response(
                {"error": str(exc)}, status=status.HTTP_429_TOO_MANY_REQUESTS
            )
        except (OTPExpiredError, OTPInvalidError) as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        user.is_verified = True
        user.save(update_fields=["is_verified"])
        return Response({"verified": True}, status=status.HTTP_200_OK)

    def _resend(self, user):
        if user is None or user.is_verified:
            return Response({"message": OTP_SENT_MESSAGE}, status=status.HTTP_200_OK)

        verification, _ = EmailVerificationOTP.objects.get_or_create(user=user)
        code = generate_otp()

        try:
            verification.generate(code=code)
        except OTPBlockedError as exc:
            return Response(
                {"error": str(exc)}, status=status.HTTP_429_TOO_MANY_REQUESTS
            )

        send_otp(user.email, code=code)
        return Response({"message": OTP_SENT_MESSAGE}, status=status.HTTP_200_OK)


class GetCurrentUserAPIView(generics.RetrieveAPIView):
    serializer_class = CurrentUserSerializer
    # Was AllowAny: an anonymous request would reach the serializer with an
    # AnonymousUser and fail with a 500.
    permission_classes: ClassVar[list[type[BasePermission]]] = [IsAuthenticated]

    def get_object(self):
        return User.objects.select_related("profile").get(pk=self.request.user.pk)


class ProfileViewSet(viewsets.ModelViewSet):
    queryset = UserProfile.objects.all()
    permission_classes = [IsAuthenticated, CanEditOwnProfilePermission]
    serializer_class = ProfileSerializer
    lookup_field = "username"
    lookup_value_regex = r"[^/]+"
    http_method_names = ["get", "put", "patch"]

    def get_object(self):
        profile = get_object_or_404(
            self.get_queryset(),
            user__username=self.kwargs["username"],
        )
        self.check_object_permissions(self.request, profile)
        return profile


class RequestPasswordResetView(APIView):
    permission_classes: ClassVar[list[type[BasePermission]]] = [AllowAny]
    throttle_classes: ClassVar[list] = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request, format=None):
        email = str(request.data.get("email") or "").strip()
        user = User.objects.filter(email__iexact=email).first() if email else None

        if user is not None:
            token = PasswordResetToken.for_user(user)
            send_password_reset_link(email=user.email, token=token)

        return Response({"detail": RESET_SENT_MESSAGE}, status=status.HTTP_200_OK)


class ConfirmPasswordResetView(APIView):
    permission_classes: ClassVar[list[type[BasePermission]]] = [AllowAny]
    throttle_classes: ClassVar[list] = [ScopedRateThrottle]
    throttle_scope = "password_reset"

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
            user_id = token.get("user_id")
            if user_id is None:
                raise TokenError("Token has no user.")

            with atomic():
                # Lock the row so two requests can't both use the same token.
                user = User.objects.select_for_update().get(pk=user_id)

                # The token embeds the tail of the current password hash, so it
                # stops working once the password has changed.
                if not constant_time_compare(
                    str(token.get("password_hash")), user.password[-10:]
                ):
                    raise TokenError("This token has already been used.")

                try:
                    password_validation.validate_password(new_password, user)
                except DjangoValidationError as exc:
                    messages = list(exc.messages)
                    return Response(
                        {"detail": messages[0], "new_password": messages},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                user.set_password(new_password)
                user.save(update_fields=["password"])
        except (TokenError, User.DoesNotExist):
            # Same answer for a bad token and a missing user.
            return Response(
                {"detail": INVALID_RESET_TOKEN_MESSAGE},
                status=status.HTTP_400_BAD_REQUEST,
            )

        successful_password_reset(user.email)
        return Response(
            {"detail": "Password has been reset successfully."},
            status=status.HTTP_200_OK,
        )
