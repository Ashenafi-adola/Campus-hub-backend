from django.urls import path
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register("profile", views.ProfileViewSet, basename="profile")

urlpatterns = [
    path("register/", views.CreateUserAPIView.as_view()),
    path("logout/", views.LogoutView.as_view()),
    path("verify/", views.VerifyEmailAPIView.as_view()),
    path("me/", views.GetCurrentUserAPIView.as_view()),
    path("password-reset/", views.RequestPasswordResetView.as_view()),
    path("password-reset/confirm/", views.ConfirmPasswordResetView.as_view()),
    path("change-password/", views.ChangePasswordAPIView.as_view()),
] + router.urls
