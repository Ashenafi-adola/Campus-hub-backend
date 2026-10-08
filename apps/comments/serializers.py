from rest_framework import serializers
from .models import Comment
from apps.accounts.serializers import CurrentUserSerializer


class CommentSerializer(serializers.ModelSerializer):
    upvote = serializers.SerializerMethodField()
    downvote = serializers.SerializerMethodField()
    author = serializers.SerializerMethodField()
    score = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = [
            "id",
            "author",
            "content",
            "post",
            "created_at",
            "upvote",
            "downvote",
            "score",
        ]
        read_only_fields = [
            "author",
            "post",
            "created_at",
            "upvote",
            "downvote",
            "score",
        ]

    def get_author(self, obj):
        author = obj.author
        return CurrentUserSerializer(author, context=self.context).data

    def get_score(self, obj):
        return obj.upvote.count() - obj.downvote.count()

    def get_upvote(self, obj):
        return obj.upvote.count()

    def get_downvote(self, obj):
        return obj.downvote.count()
