from rest_framework import serializers

from apps.accounts.serializers import (
    CurrentUserSerializer,
)  # consider a public/minimal author serializer
from apps.posts.models import Post

from .models import Comment


class CommentSerializer(serializers.ModelSerializer):
    author = serializers.SerializerMethodField()
    post = serializers.PrimaryKeyRelatedField(queryset=Post.objects.all())
    parent = serializers.PrimaryKeyRelatedField(
        queryset=Comment.objects.all(), required=False, allow_null=True
    )
    accepted = serializers.BooleanField(
        read_only=True
    )  # changed via a dedicated, permission-checked action
    upvote = serializers.SerializerMethodField()
    downvote = serializers.SerializerMethodField()
    score = serializers.SerializerMethodField()
    replies = serializers.SerializerMethodField()
    upvoted = serializers.SerializerMethodField()
    downvoted = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = [
            "id",
            "author",
            "content",
            "post",
            "parent",
            "accepted",
            "created_at",
            "upvote",
            "downvote",
            "score",
            "replies",
            "upvoted",
            "downvoted",
        ]
        read_only_fields = ["id", "created_at"]

    # ---- validation ----
    def validate_content(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Comment content cannot be empty.")
        return value

    def validate(self, attrs):
        if self.instance is not None:
            # post/parent are immutable after creation
            for field in ("post", "parent"):
                if field in attrs and attrs[field] != getattr(self.instance, field):
                    raise serializers.ValidationError(
                        {field: f"{field} cannot be changed."}
                    )
            return attrs

        parent = attrs.get("parent")
        if parent is not None and parent.post_id != attrs["post"].pk:
            raise serializers.ValidationError(
                {"parent": "A reply must belong to the same post as its parent."}
            )
        return attrs

    # ---- read-only computed fields ----
    def get_author(self, obj):
        return CurrentUserSerializer(obj.author, context=self.context).data

    def get_upvote(self, obj):
        count = getattr(obj, "upvote_count", None)
        return obj.upvote.count() if count is None else count

    def get_downvote(self, obj):
        count = getattr(obj, "downvote_count", None)
        return obj.downvote.count() if count is None else count

    def get_score(self, obj):
        return self.get_upvote(obj) - self.get_downvote(obj)

    def get_replies(self, obj):
        return CommentSerializer(
            obj.replies.all(), many=True, context=self.context
        ).data

    def _user(self):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return user if user is not None and user.is_authenticated else None

    def get_upvoted(self, obj):
        user = self._user()
        if user is None:
            return False
        flag = getattr(obj, "is_upvoted", None)
        return obj.upvote.filter(pk=user.pk).exists() if flag is None else flag

    def get_downvoted(self, obj):
        user = self._user()
        if user is None:
            return False
        flag = getattr(obj, "is_downvoted", None)
        return obj.downvote.filter(pk=user.pk).exists() if flag is None else flag
