from django.urls import path

from . import views

urlpatterns = [
    path("register/", views.CreateUserAPIView.as_view()),
    path("logout/", views.LogoutView.as_view()),
    path("verify/", views.VerifyEmailAPIView.as_view()),
    path("me/", views.GetCurrentUserAPIView.as_view()),
    path("password-reset/", views.RequestPasswordResetView.as_view()),
    path("password-reset/confirm/", views.ConfirmPasswordResetView.as_view()),
]
