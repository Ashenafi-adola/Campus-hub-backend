from copy import copy
from datetime import timedelta
from typing import ClassVar

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.accounts.serializers import CurrentUserSerializer
from apps.communities.models import Community
from apps.communities.serializers import CommunitySerializer

from .models import PollOption, PollVote, Post, SavedPost


class PostSerializer(serializers.ModelSerializer):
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
        child=serializers.CharField(),
        required=False,
        write_only=True,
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

        read_only_fields: ClassVar[list[str]] = [
            "author",
            "community",
            "score",
            "upvote",
            "downvote",
            "created_at",
            "upvoted",
            "downvoted",
            "excerpt",
            "images",
            "comment_count",
            "community_id",
            "is_saved",
            "answered",
        ]
        extra_kwargs = {
            "image1": {"write_only": True},
            "image2": {"write_only": True},
            "image3": {"write_only": True},
            "image4": {"write_only": True},
        }

    def get_is_saved(self, obj):
        request = self.context.get("request")
        if request is None:
            return False
        return obj.saved_post.filter(user=request.user).exists()

    def get_author(self, obj):
        return CurrentUserSerializer(
            obj.author,
            context=self.context,
        ).data

    def set_poll_length(self, value):
        if value is not None:
            return timedelta(days=value)
        return timedelta(days=1)

    def get_polls(self, obj):
        return PollOptionSerializer(
            obj.poll_options.all(),
            many=True,
            context=self.context,
        ).data

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation["polls"] = self.get_polls(instance)
        return representation

    def create(self, validated_data):
        poll_texts = validated_data.pop("polls", [])
        post = super().create(validated_data)
        PollOption.objects.bulk_create(
            [PollOption(post=post, text=text) for text in poll_texts]
        )
        return post

    def get_community(self, obj):
        return CommunitySerializer(
            obj.community,
            context=self.context,
        ).data

    def get_images(self, obj):
        images = []
        request = self.context.get("request")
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
        return obj.comment_set.count()

    def get_score(self, obj):
        return obj.upvote.count() - obj.downvote.count()

    def get_upvote(self, obj):
        return obj.upvote.count()

    def get_downvote(self, obj):
        return obj.downvote.count()

    def get_upvoted(self, obj):
        request = self.context.get("request")
        if request is None or not getattr(request.user, "is_authenticated", False):
            return False
        return obj.upvote.filter(pk=request.user.pk).exists()

    def get_downvoted(self, obj):
        request = self.context.get("request")
        if request is None or not getattr(request.user, "is_authenticated", False):
            return False
        return obj.downvote.filter(pk=request.user.pk).exists()

    def validate_title(self, value):
        title = value.strip()
        if not title:
            raise serializers.ValidationError("Post title cannot be empty.")
        return title

    def validate_content(self, value):
        return value.strip()

    def validate(self, attrs):
        post = copy(self.instance) if self.instance else Post()
        for field, value in attrs.items():
            setattr(post, field, value)

        try:
            post.clean()
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                error.message_dict if hasattr(error, "message_dict") else error.messages
            ) from error

        for field in ("title", "content"):
            if field in attrs:
                attrs[field] = getattr(post, field)
        return attrs


class PollOptionSerializer(serializers.ModelSerializer):
    option_votes = serializers.SerializerMethodField()
    voted = serializers.SerializerMethodField()

    class Meta:
        model = PollOption
        fields = ["id", "post", "text", "option_votes", "voted"]

    def get_option_votes(self, obj):
        return obj.option_votes.filter(is_active=True).count()

    def get_voted(self, obj):
        request = self.context.get("request")
        if request is None or not getattr(request.user, "is_authenticated", False):
            return False
        return obj.option_votes.filter(user=request.user, is_active=True).exists()


class PollVoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = PollVote
        fields = ["id", "user", "option"]


class SavedPostSerializer(serializers.ModelSerializer):
    post = serializers.SerializerMethodField()
    post_id = serializers.PrimaryKeyRelatedField(
        source="post",
        queryset=Post.objects.all(),
        write_only=True,
    )
    user = serializers.SerializerMethodField()

    class Meta:
        model = SavedPost
        fields = [
            "id",
            "post",
            "post_id",
            "user",
            "created_at",
        ]

        read_only_fields = ["user", "created_at"]

    def validate_post_id(self, post):
        request = self.context.get("request")
        if (
            request is not None
            and request.user.is_authenticated
            and SavedPost.objects.filter(user=request.user, post=post).exists()
        ):
            raise serializers.ValidationError("This post is already saved.")
        return post

    def get_user(self, obj):
        return CurrentUserSerializer(
            obj.user,
            context=self.context,
        ).data

    def get_post(self, obj):
        return PostSerializer(
            obj.post,
            context=self.context,
        ).data
