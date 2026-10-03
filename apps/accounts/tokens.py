from datetime import timedelta

from rest_framework_simplejwt.tokens import Token


class PasswordResetToken(Token):
    token_type = "password_reset"
    lifetime = timedelta(minutes=5)

    @classmethod
    def for_user(cls, user):
        token = super().for_user(user)
        token["password_hash"] = user.password[-10:]
        return token
