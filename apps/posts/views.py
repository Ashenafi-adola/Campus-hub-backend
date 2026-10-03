from rest_framework.permissions import (
    SAFE_METHODS,
    BasePermission,
    IsAuthenticatedOrReadOnly,
)
from rest_framework.viewsets import ModelViewSet

from .models import Post
from .serializers import PostSerializer


class IsPostAuthorOrReadOnly(BasePermission):
    def has_object_permission(self, request, view, obj):
        return request.method in SAFE_METHODS or obj.author_id == request.user.id


class PostViewSet(ModelViewSet):
    permission_classes = [IsAuthenticatedOrReadOnly, IsPostAuthorOrReadOnly]
    queryset = Post.objects.select_related("author", "community")
    serializer_class = PostSerializer
    lookup_field = "slug"

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)
