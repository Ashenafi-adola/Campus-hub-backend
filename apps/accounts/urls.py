from django.urls import path

from . import views

urlpatterns = [
    path("register/", views.CreateUserAPIView.as_view()),
    path("verify/", views.VerifyEmailAPIView.as_view()),
    path("me/", views.GetCurrentUserAPIView.as_view()),
]
