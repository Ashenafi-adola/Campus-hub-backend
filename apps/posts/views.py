from rest_framework import status
from rest_framework.permissions import (
    IsAuthenticatedOrReadOnly,
    IsAuthenticated,
)
from rest_framework.viewsets import ModelViewSet
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.posts.permissions import IsPostAuthorOrReadOnly

from .models import PollOption, PollVote, Post
from .serializers import PollOptionSerializer, PollVoteSerializer, PostSerializer


class PostViewSet(ModelViewSet):
    permission_classes = [IsAuthenticatedOrReadOnly, IsPostAuthorOrReadOnly]
    serializer_class = PostSerializer
    lookup_field = "slug"

    def get_permissions(self):
        my_posts = self.request.query_params.get("my_posts", "").lower()
        if self.action == "list" and my_posts in {"true": "1"}:
            return [IsAuthenticated()]
        return super().get_permissions()

    def get_queryset(self):
        qs = Post.objects.select_related("author", "community")
        my_posts = self.request.query_params.get("my_posts", "").lower()
        if my_posts in {"true", "1"}:
            qs = qs.filter(author=self.request.user)
        qs.order_by("created_at")
        return qs

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)

    def _toggle_vote(self, post, user, vote_field, opposite_vote_field):
        votes = getattr(post, vote_field)
        if votes.filter(pk=user.pk).exists():
            votes.remove(user)
        else:
            votes.add(user)
            getattr(post, opposite_vote_field).remove(user)

        return Response(self.get_serializer(post).data)

    @action(methods=["POST"], detail=True, permission_classes=[IsAuthenticated])
    def upvote(self, request, slug=None):
        post = self.get_object()
        return self._toggle_vote(post, request.user, "upvote", "downvote")

    @action(methods=["POST"], detail=True, permission_classes=[IsAuthenticated])
    def downvote(self, request, slug=None):
        post = self.get_object()
        return self._toggle_vote(post, request.user, "downvote", "upvote")


class PollOptionViewSet(ModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = PollOptionSerializer
    queryset = PollOption.objects.all()

    @action(detail=True, methods=["post"])
    def vote(self, request, pk=None):
        poll_option = self.get_object()
        vote = PollVote.objects.filter(
            option__post=poll_option.post,
            user=request.user,
        ).first()
        if vote is None:
            PollVote.objects.create(option=poll_option, user=request.user)
        elif vote.option == poll_option:
            vote.is_active = not vote.is_active
            vote.save(update_fields=["is_active"])
        else:
            vote.is_active = True
            vote.option = poll_option
            vote.save(update_fields=["is_active", "option"])

        vote_count = poll_option.option_votes.filter(is_active=True).count()
        return Response(
            {"votes": vote_count, "total": vote_count},
            status=status.HTTP_200_OK,
        )
