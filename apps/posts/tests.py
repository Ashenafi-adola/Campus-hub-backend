from django.core.exceptions import ValidationError
from django.test import TestCase
from django.contrib.auth import get_user_model

from apps.communities.models import Community
from apps.posts.models import Post

User = get_user_model()


class PostModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="author@example.com",
            username="author",
            password="secret123",
            bio="Test author bio",
        )
        self.community = Community.objects.create(
            name="Campus Tech Circle",
            description="A community for campus tech discussions.",
            creator=self.user,
        )

    def test_post_generates_slug_from_title(self):
        post = Post.objects.create(
            author=self.user,
            community=self.community,
            title="AI and Machine Learning Weekly",
            content="This week we discussed ML ideas.",
            post_type="question",
            status="published",
        )

        self.assertEqual(post.slug, "ai-and-machine-learning-weekly")

    def test_post_string_representation_uses_title(self):
        post = Post(
            author=self.user,
            community=self.community,
            title="Welcome Post",
            content="Hello campus!",
            post_type="file",
            status="draft",
        )

        self.assertEqual(str(post), "Welcome Post")

    def test_post_excerpt_truncates_long_content(self):
        content = "A" * 150
        post = Post(
            author=self.user,
            community=self.community,
            title="Long Content",
            content=content,
            post_type="link",
            status="published",
        )

        self.assertTrue(post.excerpt.endswith("..."))
        self.assertEqual(len(post.excerpt), 123)

    def test_blank_title_raises_validation_error(self):
        post = Post(
            author=self.user,
            community=self.community,
            title="   ",
            content="This should fail.",
            post_type="question",
            status="published",
        )

        with self.assertRaises(ValidationError):
            post.save()

    def test_invalid_post_type_raises_validation_error(self):
        post = Post(
            author=self.user,
            community=self.community,
            title="Invalid Type",
            content="This should fail.",
            post_type="invalid-type",
            status="published",
        )

        with self.assertRaises(ValidationError):
            post.save()

    def test_invalid_status_raises_validation_error(self):
        post = Post(
            author=self.user,
            community=self.community,
            title="Invalid Status",
            content="This should fail.",
            post_type="image",
            status="not-a-status",
        )

        with self.assertRaises(ValidationError):
            post.save()
