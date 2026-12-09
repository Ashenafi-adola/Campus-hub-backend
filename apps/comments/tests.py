from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from types import SimpleNamespace

from apps.comments.models import Comment
from apps.comments.serializers import CommentSerializer
from apps.communities.models import Community, CommunityMember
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
        self.client = APIClient()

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

    def test_authenticated_user_can_upvote_and_toggle_vote_off(self):
        comment = Comment.objects.create(
            author=self.user,
            post=self.post,
            content="Vote on this comment.",
        )
        self.client.force_authenticate(user=self.user)
        upvote_url = reverse("comments-upvote", args=[comment.pk])

        added_response = self.client.post(upvote_url)
        self.assertEqual(added_response.status_code, status.HTTP_200_OK)
        self.assertEqual(added_response.data["upvote"], 1)
        self.assertEqual(added_response.data["downvote"], 0)
        self.assertEqual(added_response.data["score"], 1)

        removed_response = self.client.post(upvote_url)
        self.assertEqual(removed_response.status_code, status.HTTP_200_OK)
        self.assertEqual(removed_response.data["upvote"], 0)
        self.assertEqual(removed_response.data["score"], 0)

    def test_reply_can_be_downvoted_and_switching_vote_removes_upvote(self):
        parent = Comment.objects.create(
            author=self.user,
            post=self.post,
            content="Parent comment.",
        )
        reply = Comment.objects.create(
            author=self.user,
            post=self.post,
            parent=parent,
            content="Reply to vote on.",
        )
        reply.upvote.add(self.user)
        self.client.force_authenticate(user=self.user)

        response = self.client.post(reverse("comments-downvote", args=[reply.pk]))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["upvote"], 0)
        self.assertEqual(response.data["downvote"], 1)
        self.assertEqual(response.data["score"], -1)
        self.assertFalse(reply.upvote.filter(pk=self.user.pk).exists())
        self.assertTrue(reply.downvote.filter(pk=self.user.pk).exists())

    def test_only_one_top_level_comment_can_be_accepted_per_post(self):
        Comment.objects.create(
            author=self.user,
            post=self.post,
            content="Accepted answer",
            accepted=True,
        )

        with self.assertRaises(ValidationError):
            Comment(
                author=self.user,
                post=self.post,
                content="Another accepted answer",
                accepted=True,
            ).save()

        parent = Comment.objects.create(
            author=self.user,
            post=self.post,
            content="Parent comment",
        )

        with self.assertRaises(ValidationError):
            Comment(
                author=self.user,
                post=self.post,
                parent=parent,
                content="Nested accepted answer",
                accepted=True,
            ).save()


class CommentSerializerTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="comment-serializer@example.com",
            username="comment-serializer",
            password="secret123",
        )
        self.community = Community.objects.create(
            name="Comment Serializer Community",
            description="A community for comment serializer checks.",
            creator=self.user,
        )
        self.post = Post.objects.create(
            author=self.user,
            community=self.community,
            title="Serializer comment post",
            content="Post content for serializer tests.",
            post_type="question",
            status="published",
        )

    def test_serializer_allows_reply_parent_and_accepted_flag(self):
        parent = Comment.objects.create(
            author=self.user,
            post=self.post,
            content="Original discussion",
        )

        serializer = CommentSerializer(
            data={
                "content": "This is a reply",
                "post": self.post.id,
                "parent": parent.id,
                "accepted": False,
            }
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        comment = serializer.save(author=self.user)
        self.assertEqual(comment.parent, parent)
        self.assertFalse(comment.accepted)

    def test_serializer_rejects_post_in_private_community_for_non_member(self):
        non_member = User.objects.create_user(
            email="private-non-member@example.com",
            username="private-non-member",
            password="secret123",
        )
        private_community = Community.objects.create(
            name="Private Comment Community",
            description="Private community.",
            creator=self.user,
            is_private=True,
        )
        private_post = Post.objects.create(
            author=self.user,
            community=private_community,
            title="Private post",
            content="Private content.",
            post_type="question",
            status="published",
        )

        serializer = CommentSerializer(
            data={"content": "Comment", "post": private_post.pk},
            context={"request": SimpleNamespace(user=non_member)},
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("post", serializer.errors)

    def test_serializer_allows_post_in_private_community_for_member(self):
        private_community = Community.objects.create(
            name="Private Member Community",
            description="Private member community.",
            creator=self.user,
            is_private=True,
        )
        CommunityMember.objects.create(
            community=private_community,
            user=self.user,
            role="member",
        )
        private_post = Post.objects.create(
            author=self.user,
            community=private_community,
            title="Private member post",
            content="Private member content.",
            post_type="question",
            status="published",
        )

        serializer = CommentSerializer(
            data={"content": "Comment", "post": private_post.pk},
            context={"request": SimpleNamespace(user=self.user)},
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)


class CommentVisibilityTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(
            email="visibility-author@example.com",
            username="visibility-author",
            password="secret123",
        )
        self.community = Community.objects.create(
            name="Comment Community",
            description="A community for comment tests.",
            creator=self.author,
        )
        self.member = User.objects.create_user(
            email="visibility-member@example.com",
            username="visibility-member",
            password="secret123",
        )
        self.non_member = User.objects.create_user(
            email="visibility-non-member@example.com",
            username="visibility-non-member",
            password="secret123",
        )
        self.public_community = Community.objects.create(
            name="Public visibility community",
            description="Public community.",
            creator=self.author,
        )
        self.private_community = Community.objects.create(
            name="Private visibility community",
            description="Private community.",
            creator=self.author,
            is_private=True,
        )
        CommunityMember.objects.create(
            community=self.private_community,
            user=self.member,
        )
        self.public_post = Post.objects.create(
            author=self.author,
            community=self.public_community,
            title="Public post",
            content="Public content.",
            post_type="question",
            status="published",
        )
        self.private_post = Post.objects.create(
            author=self.author,
            community=self.private_community,
            title="Private post",
            content="Private content.",
            post_type="question",
            status="published",
        )
        self.public_comment = Comment.objects.create(
            author=self.author,
            post=self.public_post,
            content="Public comment.",
        )
        self.private_comment = Comment.objects.create(
            author=self.author,
            post=self.private_post,
            content="Private comment.",
        )
        self.private_reply = Comment.objects.create(
            author=self.author,
            post=self.private_post,
            parent=self.private_comment,
            content="Private reply.",
        )
        self.client = APIClient()

    def _list_comments(self, user, post):
        if user is not None:
            self.client.force_authenticate(user=user)
        else:
            self.client.force_authenticate(user=None)
        return self.client.get(
            reverse("comments-list"),
            {"post_id": post.pk},
        )

    def test_anonymous_and_non_member_users_only_see_public_comments(self):
        public_response = self._list_comments(None, self.public_post)
        self.assertEqual(public_response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [comment["id"] for comment in public_response.data],
            [self.public_comment.pk],
        )

        private_response = self._list_comments(self.non_member, self.private_post)
        self.assertEqual(private_response.status_code, status.HTTP_200_OK)
        self.assertEqual(private_response.data, [])

        detail_response = self.client.get(
            reverse("comments-detail", args=[self.private_comment.pk])
        )
        self.assertEqual(detail_response.status_code, status.HTTP_404_NOT_FOUND)

    def test_active_members_can_see_private_comments_and_replies(self):
        response = self._list_comments(self.member, self.private_post)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [comment["id"] for comment in response.data],
            [self.private_comment.pk],
        )
        self.assertEqual(
            [reply["id"] for reply in response.data[0]["replies"]],
            [self.private_reply.pk],
        )

    def test_serializer_allows_owner_to_comment_on_draft(self):
        draft_post = Post.objects.create(
            author=self.author,
            community=self.community,
            title="Draft post",
            content="Draft content.",
            post_type="question",
            status="draft",
        )

        serializer = CommentSerializer(
            data={"content": "Comment", "post": draft_post.pk},
            context={"request": SimpleNamespace(user=self.author)},
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
