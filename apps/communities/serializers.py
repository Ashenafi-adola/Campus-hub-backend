from rest_framework import serializers

from apps.accounts.serializers import CurrentUserSerializer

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
            "member_count",
            "is_member",
            "can_manage",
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
