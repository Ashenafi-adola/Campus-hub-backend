import json
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import QueryDict
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.communities.models import Community, CommunityMember
from apps.posts.models import PollOption, PollVote, Post, SavedPost
from apps.posts.serializers import (
    PollOptionSerializer,
    PollVoteSerializer,
    PostSerializer,
    SavedPostSerializer,
)

User = get_user_model()


class PostModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="author@example.com",
            username="author",
            password="secret123",
        )
        self.community = Community.objects.create(
            name="Campus Tech Circle",
            description="A community for campus tech discussions.",
            creator=self.user,
        )

    def test_question_title_is_normalized_once(self):
        post = Post.objects.create(
            author=self.user,
            community=self.community,
            title="  Where to study?  ",
            content="Looking for a quiet place.",
            post_type="question",
        )
        post.save()
        post.save()
        self.assertEqual(post.title, "Where to study?")
        self.assertEqual(post.title, "Where to study?")

    def test_poll_post_accepts_positive_duration(self):
        post = Post.objects.create(
            author=self.user,
            community=self.community,
            title="Best study time",
            post_type="poll",
            poll_length=timedelta(days=1),
        )

        self.assertEqual(post.poll_length, timedelta(days=1))
        self.assertEqual(post.title, "Best study time")

    def test_saved_post_has_user_and_post_reverse_relations(self):
        post = Post.objects.create(
            author=self.user,
            community=self.community,
            title="Save this post",
            content="Useful information.",
            post_type="discussion",
        )

        saved_post = SavedPost.objects.create(post=post, user=self.user)

        self.assertEqual(self.user.saved_by.get(), saved_post)
        self.assertEqual(post.saved_post.get(), saved_post)

    def test_user_cannot_save_the_same_post_twice(self):
        post = Post.objects.create(
            author=self.user,
            community=self.community,
            title="Save only once",
            content="Useful information.",
            post_type="discussion",
        )
        SavedPost.objects.create(post=post, user=self.user)

        with self.assertRaises(IntegrityError), transaction.atomic():
            SavedPost.objects.create(post=post, user=self.user)

    def test_saved_post_serializer_accepts_post_id_and_returns_post_details(self):
        post = Post.objects.create(
            author=self.user,
            community=self.community,
            title="Save this post",
            content="Useful information.",
            post_type="discussion",
        )
        serializer = SavedPostSerializer(
            data={"post_id": post.pk},
            context={"request": type("Request", (), {"user": self.user})()},
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        saved_post = serializer.save(user=self.user)

        self.assertEqual(saved_post.post, post)
        self.assertNotIn("post_id", serializer.data)
        self.assertEqual(serializer.data["post"]["id"], post.pk)
        self.assertEqual(serializer.data["user"]["id"], self.user.pk)

    def test_saved_post_serializer_rejects_duplicate_save(self):
        post = Post.objects.create(
            author=self.user,
            community=self.community,
            title="Save this post",
            content="Useful information.",
            post_type="discussion",
        )
        SavedPost.objects.create(post=post, user=self.user)
        serializer = SavedPostSerializer(
            data={"post_id": post.pk},
            context={"request": type("Request", (), {"user": self.user})()},
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("post_id", serializer.errors)

    def test_poll_options_are_stored_as_related_rows(self):
        post = Post.objects.create(
            author=self.user,
            community=self.community,
            title="Best study time",
            post_type="poll",
            poll_length=timedelta(days=1),
        )
        morning = PollOption.objects.create(post=post, text="Morning")
        evening = PollOption.objects.create(post=post, text="Evening")

        self.assertEqual(list(post.poll_options.all()), [morning, evening])

    def test_poll_requires_positive_duration(self):
        post = Post(
            author=self.user,
            community=self.community,
            title="Best study time",
            post_type="poll",
            poll_length=timedelta(0),
        )

        with self.assertRaises(ValidationError):
            post.save()

    def test_image_post_requires_at_least_one_image(self):
        post = Post(
            author=self.user,
            community=self.community,
            title="Campus event",
            post_type="image",
        )

        with self.assertRaises(ValidationError):
            post.save()

    def test_post_string_representation_uses_title(self):
        post = Post(
            author=self.user,
            community=self.community,
            title="Welcome Post",
            content="Hello campus!",
            post_type="discussion",
            status="draft",
        )

        self.assertEqual(str(post), "Welcome Post")

    def test_post_excerpt_truncates_long_content(self):
        content = "A" * 370
        post = Post(
            author=self.user,
            community=self.community,
            title="Long Content",
            content=content,
            post_type="discussion",
            status="published",
        )

        self.assertTrue(post.excerpt.endswith("..."))
        self.assertEqual(len(post.excerpt), 363)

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
            post_type="discussion",
            status="not-a-status",
        )

        with self.assertRaises(ValidationError):
            post.save()

    def test_poll_vote_is_unique_per_option_and_user(self):
        post = Post.objects.create(
            author=self.user,
            community=self.community,
            title="Best study time",
            post_type="poll",
            poll_length=timedelta(days=1),
        )
        option = PollOption.objects.create(post=post, text="Morning")

        PollVote.objects.create(option=option, user=self.user)
        with self.assertRaises(IntegrityError), transaction.atomic():
            PollVote.objects.create(option=option, user=self.user)

        self.assertEqual(option.option_votes.count(), 1)

    def test_poll_vote_can_be_deleted(self):
        post = Post.objects.create(
            author=self.user,
            community=self.community,
            title="Best study time",
            post_type="poll",
            poll_length=timedelta(days=1),
        )
        option = PollOption.objects.create(post=post, text="Morning")
        vote = PollVote.objects.create(option=option, user=self.user)

        vote.delete()

        self.assertEqual(option.option_votes.count(), 0)


class PostSerializerTests(TestCase):
    def setUp(self):
        user = User.objects.create_user(
            email="serializer@example.com",
            username="serializer",
            password="secret123",
        )
        self.community = Community.objects.create(
            name="Serializer Community",
            description="A community for serializer tests.",
            creator=user,
        )

    def test_title_must_not_be_blank(self):
        serializer = PostSerializer(data={"title": "   "})

        self.assertFalse(serializer.is_valid())
        self.assertIn("title", serializer.errors)

    def test_title_and_content_are_trimmed(self):
        serializer = PostSerializer(
            data={
                "title": "  Study group  ",
                "content": "  Let's meet.  ",
                "community_id": self.community.id,
            }
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data["title"], "Study group")
        self.assertEqual(serializer.validated_data["content"], "Let's meet.")

    def test_slug_is_not_in_post_serializer(self):
        serializer = PostSerializer(
            data={
                "title": "Study group",
                "slug": "custom-slug",
                "community_id": self.community.id,
                "post_type": "discussion",
            }
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertNotIn("slug", serializer.validated_data)
        self.assertNotIn("slug", serializer.fields)

    def test_post_serializer_accepts_indexed_poll_options_and_returns_details(self):
        user = User.objects.get(username="serializer")
        data = QueryDict("", mutable=True)
        data.update(
            {
                "title": "Best study time",
                "content": "Choose an option",
                "post_type": "poll",
                "poll_length": "1 00:00:00",
                "community_id": str(self.community.id),
                "polls[0]": " Morning ",
                "polls[1]": "Evening",
            }
        )
        serializer = PostSerializer(data=data)

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data["polls"], ["Morning", "Evening"])

        post = serializer.save(author=user)

        self.assertEqual(
            list(post.poll_options.values_list("text", flat=True)),
            ["Morning", "Evening"],
        )
        self.assertEqual(
            [option["text"] for option in serializer.data["polls"]],
            ["Morning", "Evening"],
        )

    def test_images_are_returned_as_json_serializable_urls(self):
        post = Post(image1="posts/image/photo.jpg")

        images = PostSerializer().get_images(post)

        self.assertEqual(images, [post.image1.url])
        self.assertEqual(json.loads(json.dumps(images)), images)

    def test_vote_flags_use_authenticated_request_user(self):
        user = User.objects.create_user(
            email="voter@example.com",
            username="voter",
            password="secret123",
        )
        post = Post.objects.create(
            author=user,
            community=self.community,
            title="Vote check",
            content="Check vote flags.",
        )
        post.upvote.add(user)

        serializer = PostSerializer(
            post,
            context={"request": type("Request", (), {"user": user})()},
        )

        self.assertTrue(serializer.data["upvoted"])
        self.assertFalse(serializer.data["downvoted"])

    def test_poll_option_serializer_returns_vote_count_and_voter_flag(self):
        voter = User.objects.create_user(
            email="poll-voter@example.com",
            username="poll-voter",
            password="test-password",
        )
        post = Post.objects.create(
            author=voter,
            community=self.community,
            title="Best study time",
            post_type="poll",
            poll_length=timedelta(days=1),
        )
        option = PollOption.objects.create(post=post, text="Morning")
        PollVote.objects.create(option=option, user=voter)

        serializer = PollOptionSerializer(
            option,
            context={"request": type("Request", (), {"user": voter})()},
        )

        self.assertEqual(serializer.data["option_votes"], 1)
        self.assertTrue(serializer.data["voted"])

        PollVote.objects.filter(option=option, user=voter).update(is_active=False)
        serializer = PollOptionSerializer(
            option,
            context={"request": type("Request", (), {"user": voter})()},
        )
        self.assertEqual(serializer.data["option_votes"], 0)
        self.assertFalse(serializer.data["voted"])

    def test_poll_option_serializer_returns_false_for_anonymous_or_missing_request(
        self,
    ):
        user = User.objects.create_user(
            email="poll-option-author@example.com",
            username="poll-option-author",
            password="test-password",
        )
        post = Post.objects.create(
            author=user,
            community=self.community,
            title="Best study time",
            post_type="poll",
            poll_length=timedelta(days=1),
        )
        option = PollOption.objects.create(post=post, text="Morning")

        without_request = PollOptionSerializer(option)
        anonymous_request = type(
            "Request",
            (),
            {"user": type("AnonymousUser", (), {"is_authenticated": False})()},
        )()
        anonymous = PollOptionSerializer(
            option,
            context={"request": anonymous_request},
        )

        self.assertFalse(without_request.data["voted"])
        self.assertFalse(anonymous.data["voted"])

    def test_post_serializer_returns_poll_options_with_vote_data(self):
        author = User.objects.create_user(
            email="poll-post-author@example.com",
            username="poll-post-author",
            password="test-password",
        )
        voter = User.objects.create_user(
            email="poll-post-voter@example.com",
            username="poll-post-voter",
            password="test-password",
        )
        post = Post.objects.create(
            author=author,
            community=self.community,
            title="Best study time",
            post_type="poll",
            poll_length=timedelta(days=1),
        )
        option = PollOption.objects.create(post=post, text="Morning")
        PollVote.objects.create(option=option, user=voter)

        serializer = PostSerializer(
            post,
            context={"request": type("Request", (), {"user": voter})()},
        )

        self.assertEqual(
            serializer.data["polls"],
            [
                {
                    "id": option.id,
                    "post": post.id,
                    "text": "Morning",
                    "option_votes": 1,
                    "voted": True,
                }
            ],
        )

    def test_poll_vote_serializer_returns_user_and_option_ids(self):
        user = User.objects.create_user(
            email="poll-serializer-voter@example.com",
            username="poll-serializer-voter",
            password="test-password",
        )
        post = Post.objects.create(
            author=user,
            community=self.community,
            title="Best study time",
            post_type="poll",
            poll_length=timedelta(days=1),
        )
        option = PollOption.objects.create(post=post, text="Morning")
        vote = PollVote.objects.create(option=option, user=user)

        serializer = PollVoteSerializer(vote)

        self.assertEqual(serializer.data["user"], user.id)
        self.assertEqual(serializer.data["option"], option.id)


class PostViewSetTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(
            email="author@example.com",
            username="author",
            password="secret123",
        )
        self.other_user = User.objects.create_user(
            email="other@example.com",
            username="other",
            password="secret123",
        )
        self.community = Community.objects.create(
            name="Campus Tech Circle",
            description="A community for campus tech discussions.",
            creator=self.author,
        )
        self.post = Post.objects.create(
            author=self.author,
            community=self.community,
            title="Study group",
            content="the content of the post is this",
        )
        self.client = APIClient()

    def test_posts_list_is_paginated(self):
        for index in range(2):
            Post.objects.create(
                author=self.author,
                community=self.community,
                title=f"Pagination post {index}",
                content="Post content.",
            )
        self.client.force_authenticate(user=self.author)

        response = self.client.get(
            reverse("post-list"),
            {"my_posts": "true", "page_size": 1},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 3)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertIsNotNone(response.data["next"])
        self.assertIsNone(response.data["previous"])

        next_page = self.client.get(response.data["next"])
        self.assertEqual(next_page.status_code, status.HTTP_200_OK)
        self.assertNotEqual(
            response.data["results"][0]["id"],
            next_page.data["results"][0]["id"],
        )

    def test_authenticated_feed_only_includes_relevant_communities_and_own_posts(self):
        CommunityMember.objects.create(
            community=self.community,
            user=self.other_user,
        )
        unrelated_community = Community.objects.create(
            name="Unrelated Community",
            description="A community the user has not joined.",
            creator=self.author,
        )
        Post.objects.create(
            author=self.author,
            community=unrelated_community,
            title="Unrelated post",
            content="Not relevant to this user.",
        )
        own_post = Post.objects.create(
            author=self.other_user,
            community=unrelated_community,
            title="My post",
            content="My own post.",
        )
        self.client.force_authenticate(user=self.other_user)

        response = self.client.get(reverse("post-list"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(
            [post["id"] for post in response.data["results"]],
            [own_post.pk, self.post.pk],
        )

    def test_user_posts_action_is_paginated(self):
        Post.objects.create(
            author=self.author,
            community=self.community,
            title="Another author post",
            content="Post content.",
        )
        self.client.force_authenticate(user=self.author)

        response = self.client.get(
            reverse("post-user-posts", kwargs={"username": self.author.username}),
            {"page_size": 1},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertIsNotNone(response.data["next"])

    def test_popular_action_returns_relevant_posts_by_vote_score(self):
        CommunityMember.objects.create(
            community=self.community,
            user=self.other_user,
        )
        popular_post = Post.objects.create(
            author=self.author,
            community=self.community,
            title="Popular post",
            content="Relevant and popular.",
        )
        popular_post.upvote.add(self.author, self.other_user)

        unrelated_community = Community.objects.create(
            name="Unrelated Community",
            description="A community the user has not joined.",
            creator=self.author,
        )
        unrelated_post = Post.objects.create(
            author=self.author,
            community=unrelated_community,
            title="Unrelated popular post",
            content="Popular, but not relevant.",
        )
        unrelated_post.upvote.add(self.author, self.other_user)
        self.client.force_authenticate(user=self.other_user)

        response = self.client.get(reverse("post-popular"), {"page_size": 1})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(response.data["results"][0]["id"], popular_post.pk)
        self.assertIsNotNone(response.data["next"])

    def test_popular_action_requires_authentication(self):
        response = self.client.get(reverse("post-popular"))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_posts_list_filters_search_type_answered_and_score_ordering(self):
        highest_scoring = Post.objects.create(
            author=self.author,
            community=self.community,
            title="Post with votes",
            content="Searchable post content.",
            post_type="question",
            answered=False,
        )
        highest_scoring.upvote.add(self.author, self.other_user)
        Post.objects.create(
            author=self.author,
            community=self.community,
            title="Answered post",
            content="Searchable post content.",
            post_type="question",
            answered=True,
        )
        Post.objects.create(
            author=self.author,
            community=self.community,
            title="Discussion post",
            content="Searchable post content.",
            post_type="discussion",
            answered=False,
        )

        response = self.client.get(
            reverse("post-list"),
            {
                "page": 1,
                "page_size": 10,
                "search": "post",
                "ordering": "-score",
                "post_type": "question",
                "answered": "false",
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(
            [post["id"] for post in response.data["results"]],
            [highest_scoring.pk, self.post.pk],
        )

    def test_authenticated_user_can_create_post_for_community(self):
        self.client.force_authenticate(user=self.author)

        response = self.client.post(
            reverse("post-list"),
            {
                "title": "New discussion",
                "content": "Let's meet.",
                "community_id": self.community.id,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        created_post = Post.objects.get(title="New discussion")
        self.assertEqual(created_post.author, self.author)
        self.assertEqual(created_post.community, self.community)

    def test_only_author_can_update_or_delete_post(self):
        self.client.force_authenticate(user=self.other_user)
        detail_url = reverse("post-detail", args=[self.post.pk])

        update_response = self.client.patch(
            detail_url,
            {"title": "Changed title"},
            format="json",
        )
        delete_response = self.client.delete(detail_url)

        self.assertEqual(update_response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(delete_response.status_code, status.HTTP_403_FORBIDDEN)
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, "Study group")

    def test_upvote_can_be_added_and_toggled_off(self):
        self.client.force_authenticate(user=self.other_user)
        upvote_url = reverse("post-upvote", args=[self.post.pk])

        added_response = self.client.post(upvote_url)
        self.assertEqual(added_response.status_code, status.HTTP_200_OK)
        self.assertEqual(added_response.data["upvote"], 1)
        self.assertEqual(added_response.data["downvote"], 0)
        self.assertEqual(added_response.data["score"], 1)
        self.assertTrue(self.post.upvote.filter(pk=self.other_user.pk).exists())

        removed_response = self.client.post(upvote_url)
        self.assertEqual(removed_response.status_code, status.HTTP_200_OK)
        self.assertEqual(removed_response.data["upvote"], 0)
        self.assertEqual(removed_response.data["score"], 0)
        self.assertFalse(self.post.upvote.filter(pk=self.other_user.pk).exists())

    def test_switching_vote_removes_opposite_vote(self):
        self.client.force_authenticate(user=self.other_user)
        self.post.downvote.add(self.other_user)
        upvote_url = reverse("post-upvote", args=[self.post.pk])

        response = self.client.post(upvote_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["upvote"], 1)
        self.assertEqual(response.data["downvote"], 0)
        self.assertEqual(response.data["score"], 1)
        self.assertTrue(self.post.upvote.filter(pk=self.other_user.pk).exists())
        self.assertFalse(self.post.downvote.filter(pk=self.other_user.pk).exists())

    def test_downvote_returns_updated_counts(self):
        self.client.force_authenticate(user=self.other_user)
        downvote_url = reverse("post-downvote", args=[self.post.pk])

        response = self.client.post(downvote_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["upvote"], 0)
        self.assertEqual(response.data["downvote"], 1)
        self.assertEqual(response.data["score"], -1)

    def test_saved_post_endpoint_creates_for_current_user_and_blocks_updates(self):
        self.client.force_authenticate(user=self.other_user)
        bookmarks_url = reverse("bookmark-list")

        response = self.client.post(
            bookmarks_url,
            {"post_id": self.post.pk},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["post"]["id"], self.post.pk)
        self.assertEqual(response.data["user"]["id"], self.other_user.pk)
        self.assertEqual(SavedPost.objects.get().user, self.other_user)

        update_response = self.client.patch(
            reverse("bookmark-detail", args=[response.data["id"]]),
            {"post_id": self.post.pk},
            format="json",
        )
        self.assertEqual(
            update_response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED
        )

        self.client.force_authenticate(user=self.author)
        self.assertEqual(self.client.get(bookmarks_url).data, [])

    def test_poll_vote_can_be_toggled_off_and_back_on(self):
        poll = Post.objects.create(
            author=self.author,
            community=self.community,
            title="Best study time",
            post_type="poll",
            poll_length=timedelta(days=1),
        )
        option = PollOption.objects.create(post=poll, text="Morning")
        self.client.force_authenticate(user=self.other_user)
        vote_url = reverse("poll-vote", args=[option.id])

        for expected_votes in (1, 0, 1):
            response = self.client.post(vote_url)
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            self.assertEqual(response.data["votes"], expected_votes)
            self.assertEqual(response.data["total"], expected_votes)

        vote = PollVote.objects.get(option=option, user=self.other_user)
        self.assertTrue(vote.is_active)

    def test_poll_vote_switches_to_another_option(self):
        poll = Post.objects.create(
            author=self.author,
            community=self.community,
            title="Best study time",
            post_type="poll",
            poll_length=timedelta(days=1),
        )
        morning = PollOption.objects.create(post=poll, text="Morning")
        evening = PollOption.objects.create(post=poll, text="Evening")
        PollVote.objects.create(option=morning, user=self.other_user)
        self.client.force_authenticate(user=self.other_user)

        response = self.client.post(reverse("poll-vote", args=[evening.id]))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["votes"], 1)
        self.assertEqual(
            PollVote.objects.get(option__post=poll, user=self.other_user).option,
            evening,
        )

    def test_voting_for_unknown_poll_option_returns_404(self):
        self.client.force_authenticate(user=self.other_user)

        response = self.client.post(reverse("poll-vote", args=[999999]))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
