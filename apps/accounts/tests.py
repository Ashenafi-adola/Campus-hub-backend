from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from .models import User
from .serializers import UserRegistrationSerializer


class TestUserModel(TestCase):
    def test_create_user_hashes_password_and_normalizes_email(self):
        user = User.objects.create_user(
            email="TestUser@Example.com",
            password="secret123",
            username="testuser",
            first_name="Test",
            last_name="User",
        )

        self.assertEqual(user.email, "TestUser@example.com")
        self.assertTrue(user.check_password("secret123"))
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_verified)
        self.assertFalse(user.is_staff)

    def test_create_user_requires_email(self):
        with self.assertRaisesMessage(ValueError, "Email field is required"):
            User.objects.create_user(
                email="",
                password="secret123",
                username="missingemail",
            )

    def test_create_superuser_sets_staff_and_permissions_flags(self):
        admin = User.objects.create_superuser(
            email="admin@campushub.com",
            password="admin123",
            username="admin",
        )

        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_active)
        self.assertTrue(admin.is_verified)

    def test_user_string_and_full_name_helpers(self):
        user = User.objects.create_user(
            email="jane@campushub.com",
            password="secret123",
            username="jane",
            first_name="Jane",
            last_name="Doe",
        )

        self.assertEqual(str(user), "jane@campushub.com")
        self.assertEqual(user.get_full_name, "Jane Doe")


class TestUserRegistrationSerializer(TestCase):
    def test_serializer_creates_user_and_hashes_password(self):
        payload = {
            "email": "newuser@example.com",
            "username": "newuser",
            "first_name": "New",
            "last_name": "User",
            "bio": "hello world",
            "password": "secret123",
        }

        serializer = UserRegistrationSerializer(data=payload)

        self.assertTrue(serializer.is_valid(), serializer.errors)
        user = serializer.save()

        self.assertEqual(user.email, "newuser@example.com")
        self.assertTrue(user.check_password("secret123"))
        self.assertEqual(user.username, "newuser")


class TestCreateUserAPIView(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_create_user_endpoint_creates_user(self):
        payload = {
            "email": "apiuser@example.com",
            "username": "apiuser",
            "first_name": "Api",
            "last_name": "User",
            "bio": "created via endpoint",
            "password": "secret123",
        }

        response = self.client.post(
            "/api/v1/auth/register/",
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(User.objects.get().email, "apiuser@example.com")
        self.assertTrue(User.objects.get().check_password("secret123"))
