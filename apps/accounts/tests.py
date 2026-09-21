from django.test import TestCase

from .models import User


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
