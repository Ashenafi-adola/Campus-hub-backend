from rest_framework.permissions import BasePermission, SAFE_METHODS


class IsCommunityManagerOrReadOnly(BasePermission):
    """Managers (creator/admin/moderator) can edit; only the creator can delete."""

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        if view.action == "destroy":
            return obj.creator_id == request.user.pk
        return obj.can_manage(request.user)


class CanManageCategories(BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        elif request.user.is_staff:
            return True
        return False
