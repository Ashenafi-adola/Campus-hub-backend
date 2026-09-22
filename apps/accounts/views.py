from typing import ClassVar

from rest_framework import generics
from rest_framework.permissions import AllowAny

from .models import User
from .serializers import UserRegistrationSerializer


class CreateUserAPIView(generics.CreateAPIView):
    serializer_class = UserRegistrationSerializer
    queryset = User.objects.all()
    permission_classes: ClassVar[list[bool]] = [AllowAny]
