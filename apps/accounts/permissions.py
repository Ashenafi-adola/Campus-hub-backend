from rest_framework import permissions


class CanEditOwnProfilePermission(permissions.BasePermission):
    """
    Custom permission to allow users to edit their own profile.
    """

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        return request.user.username == view.kwargs.get("username")

    def has_object_permission(self, request, view, obj):
        if not request.user.is_authenticated:
            return False
        return (
            request.method in permissions.SAFE_METHODS or obj.user_id == request.user.pk
        )


class IsAccountOwner(permissions.BasePermission):
    """Allow access only to the owner of the account."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        return obj == request.user  # for related models: obj.user == request.user
