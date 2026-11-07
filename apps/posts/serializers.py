from copy import copy
from datetime import timedelta
from typing import ClassVar

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import exceptions, serializers

from apps.accounts.serializers import (
    CurrentUserSerializer,
)  # consider a minimal public serializer
from apps.communities.models import Community
from apps.communities.serializers import CommunitySerializer

from .models import PollOption, PollVote, Post, SavedPost
from .services import cast_vote  # the voting service from the previous message


def _user_from(context):
    request = context.get("request")
    user = getattr(request, "user", None)
    return user if user is not None and user.is_authenticated else None


def _can_use_community(user, community):
    """Active, and either public or the user belongs to it."""
    if not community.is_active:
        return False
    if not community.is_private:
        return True
    return user is not None and (
        community.is_member(user) or community.can_manage(user)
    )


class PostSerializer(serializers.ModelSerializer):
    DEFAULT_POLL_LENGTH = timedelta(days=1)
    MAX_POLL_LENGTH = timedelta(days=30)
    MIN_POLL_OPTIONS = 2
    MAX_POLL_OPTIONS = 10

    author = serializers.SerializerMethodField()
    community = serializers.SerializerMethodField()
    community_id = serializers.PrimaryKeyRelatedField(
        source="community",
        queryset=Community.objects.all(),
        write_only=True,
    )
    score = serializers.SerializerMethodField()
    upvote = serializers.SerializerMethodField()
    downvote = serializers.SerializerMethodField()
    upvoted = serializers.SerializerMethodField()
    downvoted = serializers.SerializerMethodField()
    excerpt = serializers.SerializerMethodField()
    comment_count = serializers.SerializerMethodField()
    images = serializers.SerializerMethodField()
    is_saved = serializers.SerializerMethodField()
    polls = serializers.ListField(
        child=serializers.CharField(max_length=255),
        required=False,
        write_only=True,
        max_length=MAX_POLL_OPTIONS,
    )

    class Meta:
        model = Post
        fields: ClassVar[list[str]] = [
            "id",
            "author",
            "content",
            "title",
            "post_type",
            "image1",
            "image2",
            "image3",
            "image4",
            "images",
            "polls",
            "poll_length",
            "community",
            "community_id",
            "score",
            "upvote",
            "downvote",
            "created_at",
            "upvoted",
            "downvoted",
            "excerpt",
            "comment_count",
            "tags",
            "is_saved",
            "answered",
        ]
        # Only auto-generated model fields belong here. Declared fields are
        # controlled by how they're declared above.
        read_only_fields: ClassVar[list[str]] = ["created_at", "answered"]
        extra_kwargs = {
            "image1": {"write_only": True},
            "image2": {"write_only": True},
            "image3": {"write_only": True},
            "image4": {"write_only": True},
        }

    # ---- read side (uses view annotations when present) ----
    def get_author(self, obj):
        return CurrentUserSerializer(obj.author, context=self.context).data

    def get_community(self, obj):
        return CommunitySerializer(obj.community, context=self.context).data

    def get_images(self, obj):
        request = self.context.get("request")
        images = []
        for image in (obj.image1, obj.image2, obj.image3, obj.image4):
            if image:
                url = image.url
                if request is not None:
                    url = request.build_absolute_uri(url)
                images.append(url)
        return images

    def get_excerpt(self, obj):
        return obj.excerpt

    def get_comment_count(self, obj):
        count = getattr(obj, "comment_total", None)
        return obj.comment_set.count() if count is None else count

    def get_upvote(self, obj):
        count = getattr(obj, "upvote_count", None)
        return obj.upvote.count() if count is None else count

    def get_downvote(self, obj):
        count = getattr(obj, "downvote_count", None)
        return obj.downvote.count() if count is None else count

    def get_score(self, obj):
        return self.get_upvote(obj) - self.get_downvote(obj)

    def get_upvoted(self, obj):
        user = _user_from(self.context)
        if user is None:
            return False
        flag = getattr(obj, "user_upvoted", None)
        return obj.upvote.filter(pk=user.pk).exists() if flag is None else flag

    def get_downvoted(self, obj):
        user = _user_from(self.context)
        if user is None:
            return False
        flag = getattr(obj, "user_downvoted", None)
        return obj.downvote.filter(pk=user.pk).exists() if flag is None else flag

    def get_is_saved(self, obj):
        user = _user_from(self.context)
        if user is None:
            return False
        flag = getattr(obj, "user_saved", None)
        return obj.saved_post.filter(user=user).exists() if flag is None else flag

    def get_polls(self, obj):
        if obj.post_type != "poll":
            return []
        return PollOptionSerializer(
            obj.poll_options.all(), many=True, context=self.context
        ).data

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation["polls"] = self.get_polls(instance)
        return representation

    # ---- validation ----
    def validate_title(self, value):
        title = value.strip()
        if not title:
            raise serializers.ValidationError("Post title cannot be empty.")
        return title

    def validate_content(self, value):
        return value.strip()

    def validate_polls(self, value):
        seen, cleaned = set(), []
        for text in value:
            text = text.strip()
            if text.casefold() in seen:
                raise serializers.ValidationError("Poll options must be unique.")
            seen.add(text.casefold())
            cleaned.append(text)
        return cleaned

    def validate_community_id(self, community):
        if not _can_use_community(_user_from(self.context), community):
            raise serializers.ValidationError("You can't post in this community.")
        return community

    def validate(self, attrs):
        is_create = self.instance is None

        if not is_create:
            if "polls" in attrs:
                raise serializers.ValidationError(
                    {"polls": "Poll options can't be changed after creation."}
                )
            if "post_type" in attrs and attrs["post_type"] != self.instance.post_type:
                raise serializers.ValidationError(
                    {"post_type": "Post type can't be changed."}
                )
            if (
                "community" in attrs
                and attrs["community"].pk != self.instance.community_id
            ):
                raise serializers.ValidationError(
                    {"community_id": "A post can't be moved to another community."}
                )

        post = Post() if is_create else copy(self.instance)
        for field, value in attrs.items():
            if field != "polls":
                setattr(post, field, value)

        # replaces the old, never-called set_poll_length()
        if is_create and post.post_type == "poll" and post.poll_length is None:
            post.poll_length = attrs["poll_length"] = self.DEFAULT_POLL_LENGTH
        if post.poll_length is not None and post.poll_length > self.MAX_POLL_LENGTH:
            raise serializers.ValidationError(
                {
                    "poll_length": f"Poll length can't exceed {self.MAX_POLL_LENGTH.days} days."
                }
            )

        try:
            post.clean()
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                error.message_dict if hasattr(error, "message_dict") else error.messages
            ) from error

        if is_create:
            poll_texts = attrs.get("polls") or []
            if post.post_type == "poll":
                if len(poll_texts) < self.MIN_POLL_OPTIONS:
                    raise serializers.ValidationError(
                        {
                            "polls": f"A poll needs at least {self.MIN_POLL_OPTIONS} options."
                        }
                    )
            elif poll_texts:
                raise serializers.ValidationError(
                    {"polls": "Only poll posts can have options."}
                )

        for field in ("title", "content"):
            if field in attrs:
                attrs[field] = getattr(post, field)
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        poll_texts = validated_data.pop("polls", [])
        post = super().create(validated_data)
        PollOption.objects.bulk_create(
            [PollOption(post=post, text=text) for text in poll_texts]
        )
        return post


class PollOptionSerializer(serializers.ModelSerializer):
    option_votes = serializers.SerializerMethodField()
    voted = serializers.SerializerMethodField()

    class Meta:
        model = PollOption
        fields = ["id", "post", "text", "option_votes", "voted"]
        read_only_fields = fields

    def get_option_votes(self, obj):
        count = getattr(obj, "active_votes", None)
        if count is None:
            return obj.option_votes.filter(is_active=True).count()
        return count

    def get_voted(self, obj):
        user = _user_from(self.context)
        if user is None:
            return False
        flag = getattr(obj, "user_voted", None)
        if flag is None:
            return obj.option_votes.filter(user=user, is_active=True).exists()
        return flag


class PollVoteSerializer(serializers.ModelSerializer):
    option = serializers.PrimaryKeyRelatedField(
        queryset=PollOption.objects.select_related("post__community")
    )

    class Meta:
        model = PollVote
        fields = ["id", "user", "option"]
        read_only_fields = ["id", "user"]

    def validate_option(self, option):
        post = option.post
        if post.status != "published" or not _can_use_community(
            _user_from(self.context), post.community
        ):
            raise serializers.ValidationError("Invalid option.")
        return option

    def create(self, validated_data):
        user = _user_from(self.context)
        if user is None:
            raise exceptions.NotAuthenticated()
        try:
            # handles closed polls, one vote per poll, and changing your choice
            return cast_vote(user, validated_data["option"])
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error


class SavedPostSerializer(serializers.ModelSerializer):
    post = serializers.SerializerMethodField()
    post_id = serializers.PrimaryKeyRelatedField(
        source="post",
        queryset=Post.objects.select_related("community"),
        write_only=True,
    )
    user = serializers.SerializerMethodField()

    class Meta:
        model = SavedPost
        fields = ["id", "post", "post_id", "user", "created_at"]
        read_only_fields = ["created_at"]

    def validate_post_id(self, post):
        user = _user_from(self.context)
        if user is None:
            raise serializers.ValidationError("Authentication required.")

        visible = post.status == "published" or post.author_id == user.pk
        if not visible or not _can_use_community(user, post.community):
            raise serializers.ValidationError("Post not found.")

        if SavedPost.objects.filter(user=user, post=post).exists():
            raise serializers.ValidationError("This post is already saved.")
        return post

    def get_user(self, obj):
        return CurrentUserSerializer(obj.user, context=self.context).data

    def get_post(self, obj):
        return PostSerializer(obj.post, context=self.context).data
