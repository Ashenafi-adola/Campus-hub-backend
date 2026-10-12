from rest_framework import serializers

from apps.accounts.serializers import CurrentUserSerializer
from apps.posts.models import Post

from .models import Comment


class CommentSerializer(serializers.ModelSerializer):
    upvote = serializers.SerializerMethodField()
    downvote = serializers.SerializerMethodField()
    author = serializers.SerializerMethodField()
    score = serializers.SerializerMethodField()
    replies = serializers.SerializerMethodField()
    post = serializers.PrimaryKeyRelatedField(queryset=Post.objects.all())
    parent = serializers.PrimaryKeyRelatedField(
        queryset=Comment.objects.all(),
        required=False,
        allow_null=True,
    )
    accepted = serializers.BooleanField(required=False, default=False)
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
        read_only_fields = [
            "author",
            "created_at",
            "upvote",
            "downvote",
            "score",
            "replies",
            "accepted",
            "upvoted",
            "downvoted",
        ]

    def get_author(self, obj):
        author = obj.author
        return CurrentUserSerializer(author, context=self.context).data

    def get_score(self, obj):
        return obj.upvote.count() - obj.downvote.count()

    def get_replies(self, obj):
        replies = obj.replies.all()
        return CommentSerializer(replies, many=True, context=self.context).data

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

    def get_upvote(self, obj):
        return obj.upvote.count()

    def get_downvote(self, obj):
        return obj.downvote.count()
