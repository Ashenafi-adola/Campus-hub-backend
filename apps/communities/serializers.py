from rest_framework import serializers

from apps.accounts.serializers import (
    PublicUserSerializer,
)  # consider a public/minimal user serializer
from apps.posts.models import Post

from .models import Category, Community, CommunityMember


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug", "description"]
        read_only_fields = ["slug"]


class CommunitySerializer(serializers.ModelSerializer):
    creator = PublicUserSerializer(read_only=True)
    category = CategorySerializer(read_only=True)
    rules = serializers.ListField(
        child=serializers.CharField(max_length=255, allow_blank=True),
        required=False,
    )
    category_id = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(),
        source="category",
        write_only=True,
        required=False,
        allow_null=True,
    )
    member_count = serializers.SerializerMethodField()
    is_member = serializers.SerializerMethodField()
    can_manage = serializers.SerializerMethodField()

    MAX_RULES = 20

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
        # only auto-generated model fields belong here; declared fields
        # above are controlled by how they're declared
        read_only_fields = [
            "slug",
            "created_at",
            "updated_at",
            "is_active",
            "is_featured",
            "color",
            "member_limit",
            "member_count",
            "is_member",
            "can_manage",
        ]

    # ---- validation ----
    def validate_rules(self, value):
        if len(value) > self.MAX_RULES:
            raise serializers.ValidationError(
                f"A community can have at most {self.MAX_RULES} rules."
            )
        return [rule.strip() for rule in value if rule.strip()]

    def validate_member_limit(self, value):
        if value is not None and self.instance is not None:
            current = self.instance.member_count
            if value < current:
                raise serializers.ValidationError(
                    f"Limit cannot be lower than the current member count ({current})."
                )
        return value

    # ---- computed fields (use view annotations when present) ----
    def _user(self):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return user if user is not None and user.is_authenticated else None

    def get_member_count(self, obj):
        count = getattr(obj, "active_member_count", None)
        return obj.member_count if count is None else count

    def get_is_member(self, obj):
        user = self._user()
        if user is None:
            return False
        flag = getattr(obj, "user_is_member", None)
        return obj.is_member(user) if flag is None else flag

    def get_can_manage(self, obj):
        user = self._user()
        if user is None:
            return False
        flag = getattr(obj, "user_can_manage", None)
        return obj.can_manage(user) if flag is None else flag


class CommunityMemberSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()

    class Meta:
        model = CommunityMember
        fields = ["id", "user", "role", "joined_at", "is_active"]
        read_only_fields = fields

    def get_user(self, obj):
        return PublicUserSerializer(obj.user, context=self.context).data


class CommunityDetailSerializer(serializers.Serializer):
    community = serializers.SerializerMethodField()
    posts = serializers.SerializerMethodField()
    members = serializers.SerializerMethodField()

    def _can_view_content(self, obj):
        if not obj.is_private:
            return True
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return False
        return obj.is_member(user) or obj.can_manage(user)

    def get_community(self, obj):
        return CommunitySerializer(obj, context=self.context).data

    def get_posts(self, obj):
        if not self._can_view_content(obj):
            return []
        from apps.posts.serializers import PostSerializer

        posts = (
            Post.objects.filter(community=obj)
            .select_related("author")
            .order_by("-created_at")
        )
        return PostSerializer(posts, many=True, context=self.context).data

    def get_members(self, obj):
        if not self._can_view_content(obj):
            return []
        members = obj.members.filter(is_active=True).select_related("user")
        return CommunityMemberSerializer(members, many=True, context=self.context).data
