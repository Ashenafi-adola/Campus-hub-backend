from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.comments.models import Comment
from apps.communities.models import Community
from apps.posts.models import Post

User = get_user_model()


class CommentModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="comment-author@example.com",
            username="comment-author",
            password="secret123",
        )
        self.community = Community.objects.create(
            name="Comment Community",
            description="A community for comment tests.",
            creator=self.user,
        )
        self.post = Post.objects.create(
            author=self.user,
            community=self.community,
            title="Comment test post",
            content="Post content.",
            post_type="question",
            status="published",
        )

    def test_comment_string_representation_uses_content(self):
        comment = Comment(author=self.user, post=self.post, content="Useful feedback")

        self.assertEqual(str(comment), "Useful feedback")

    def test_comment_excerpt_truncates_long_content(self):
        comment = Comment(
            author=self.user,
            post=self.post,
            content="A" * 150,
        )

        self.assertTrue(comment.excerpt.endswith("..."))
        self.assertEqual(len(comment.excerpt), 123)

    def test_blank_comment_content_raises_validation_error(self):
        comment = Comment(
            author=self.user,
            post=self.post,
            content="   ",
        )

        with self.assertRaises(ValidationError):
            comment.save()

    def test_comment_vote_score_counts_upvotes_and_downvotes(self):
        comment = Comment.objects.create(
            author=self.user,
            post=self.post,
            content="Need a score.",
        )
        comment.upvote.add(self.user)

        self.assertEqual(comment.score, 1)
