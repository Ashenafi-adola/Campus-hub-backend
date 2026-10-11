from typing import ClassVar

from rest_framework import serializers

from apps.accounts.serializers import CurrentUserSerializer
from apps.communities.models import Community
from apps.communities.serializers import CommunitySerializer

from .models import Post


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

    class Meta:
        model = Post
        fields: ClassVar[list[str]] = [
            "id",
            "author",
            "content",
            "title",
            "slug",
            "post_type",
            "community",
            "community_id",
            "image",
            "score",
            "upvote",
            "downvote",
            "created_at",
            "upvoted",
            "downvoted",
            "excerpt",
            "comment_count",
        ]

        read_only_fields: ClassVar[list[str]] = [
            "author",
            "community",
            "slug",
            "score",
            "upvote",
            "downvote",
            "created_at",
            "upvoted",
            "downvoted",
            "excerpt",
            "comment_count",
            "community_id",
        ]

    def get_author(self, obj):
        return CurrentUserSerializer(
            obj.author,
            context=self.context,
        ).data

    def get_community(self, obj):
        return CommunitySerializer(
            obj.community,
            context=self.context,
        ).data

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
