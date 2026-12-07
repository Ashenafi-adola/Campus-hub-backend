from .base import *

DEBUG = True

ALLOWED_HOSTS = [
    "localhost",
    "127.0.0.0.1",
]

CORS_ALLOW_CREDENTIALS = True


SECURE_SSL_REDIRECT = False

SESSION_COOKIE_SECURE = False

CSRF_COOKIE_SECURE = False

DEFAULT_FROM_EMAIL = env.str(
    "DEFAULT_FROM_EMAIL", default=EMAIL_HOST_USER or "noreply@localhost"
)
FRONTEND_URL = env.str("FRONTEND_URL", default="http://localhost:3000")
