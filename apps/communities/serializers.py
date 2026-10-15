from rest_framework import serializers

from apps.accounts.serializers import CurrentUserSerializer
from apps.posts.models import Post

from .models import Community


class CommunitySerializer(serializers.ModelSerializer):
    creator = CurrentUserSerializer(read_only=True)
    member_count = serializers.IntegerField(read_only=True)
    is_member = serializers.SerializerMethodField()
    can_manage = serializers.SerializerMethodField()

    class Meta:
        model = Community
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "icon",
            "banner",
            "creator",
            "created_at",
            "updated_at",
            "is_private",
            "is_active",
            "is_featured",
            "member_limit",
            "rules",
            "category",
            "member_count",
            "is_member",
            "can_manage",
        ]
        read_only_fields = [
            "slug",
            "creator",
            "created_at",
            "updated_at",
        ]

    def get_is_member(self, obj):
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            return obj.is_member(request.user)
        return False

    def get_can_manage(self, obj):
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            return obj.can_manage(request.user)
        return False


class CommunityDetailSerializer(serializers.Serializer):
    community = serializers.SerializerMethodField()
    posts = serializers.SerializerMethodField()

    class Meta:
        fields = ["community", "posts"]

    def get_community(self, obj):
        return CommunitySerializer(obj, context=self.context).data

    def get_posts(self, obj):
        from apps.posts.serializers import PostSerializer

        posts = Post.objects.filter(community=obj)
        return PostSerializer(posts, many=True, context=self.context).data
