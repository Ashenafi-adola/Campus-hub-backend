from rest_framework import serializers

from apps.accounts.serializers import CurrentUserSerializer
from apps.posts.models import Post

from .models import Community, Category, CommunityMember


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug", "description"]
        read_only_fields = ["slug"]


class CommunitySerializer(serializers.ModelSerializer):
    creator = CurrentUserSerializer(read_only=True)
    category = CategorySerializer(read_only=True)
    category_id = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(),
        source="category",
        write_only=True,
        required=False,
    )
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
            "category_id",
            "category",
            "member_count",
            "is_member",
            "can_manage",
            "color",
        ]
        read_only_fields = [
            "slug",
            "created_at",
            "updated_at",
            "creator",
            "is_active",
            "is_featured",
            "member_limit",
            "category",
            "member_count",
            "is_member",
            "can_manage",
            "color",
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
    members = serializers.SerializerMethodField()

    class Meta:
        fields = ["community", "posts", "members"]
        read_only_fields = ["members", "posts", "community"]

    def get_community(self, obj):
        return CommunitySerializer(obj, context=self.context).data

    def get_posts(self, obj):
        from apps.posts.serializers import PostSerializer

        posts = Post.objects.filter(community=obj)
        return PostSerializer(posts, many=True, context=self.context).data

    def get_members(self, obj):
        return CommunityMemberSerializer(
            obj.members.all(),
            many=True,
            context=self.context
        ).data

class CommunityMemberSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()
    class Meta:
        model = CommunityMember
        fields = [
            "id",
            "user",
            "role",
            "joined_at",
            "is_active",
        ]

    def get_user(self, obj):
        return CurrentUserSerializer(
            obj.user,
            context=self.context
        ).data