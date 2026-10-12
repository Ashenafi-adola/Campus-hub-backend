from rest_framework.permissions import (
    IsAuthenticatedOrReadOnly,
    IsAuthenticated,
)
from rest_framework.viewsets import ModelViewSet
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.posts.permissions import IsPostAuthorOrReadOnly
from .models import Comment
from .serializers import CommentSerializer


class CommentViewSet(ModelViewSet):
    permission_classes = [IsAuthenticatedOrReadOnly, IsPostAuthorOrReadOnly]
    serializer_class = CommentSerializer

    def get_queryset(self):
        qs = Comment.objects.select_related("author", "post").prefetch_related(
            "replies"
        )
        if self.action == "list":
            post_slug = self.request.query_params.get("post_slug")
            if not post_slug:
                return qs.none()
            return qs.filter(parent=None, post__slug=post_slug)
        return qs

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)

    def _toggle_vote(self, comment, user, vote_field, opposite_vote_field):
        votes = getattr(comment, vote_field)
        if votes.filter(pk=user.pk).exists():
            votes.remove(user)
        else:
            votes.add(user)
            getattr(comment, opposite_vote_field).remove(user)

        return Response(self.get_serializer(comment).data)

    @action(methods=["POST"], detail=True, permission_classes=[IsAuthenticated])
    def upvote(self, request, pk=None):
        comment = self.get_object()
        return self._toggle_vote(comment, request.user, "upvote", "downvote")

    @action(methods=["POST"], detail=True, permission_classes=[IsAuthenticated])
    def downvote(self, request, pk=None):
        comment = self.get_object()
        return self._toggle_vote(comment, request.user, "downvote", "upvote")
