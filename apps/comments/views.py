from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Prefetch, Q
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import (
    BasePermission,
    IsAuthenticated,
    IsAuthenticatedOrReadOnly,
)
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from apps.communities.models import CommunityMember

from .models import Comment
from .serializers import CommentSerializer


class IsCommentAuthor(BasePermission):
    def has_object_permission(self, request, view, obj):
        return obj.author_id == request.user.pk


def annotated_comments(user):
    qs = Comment.objects.select_related("author", "post").annotate(
        upvote_count=Count("upvote", distinct=True),
        downvote_count=Count("downvote", distinct=True),
    )

    if user.is_authenticated:
        qs = qs.annotate(
            _is_active_community_member=Exists(
                CommunityMember.objects.filter(
                    community_id=OuterRef("post__community_id"),
                    user_id=user.pk,
                    is_active=True,
                )
            )
        ).filter(
            Q(post__community__is_private=False) | Q(_is_active_community_member=True)
        )
    else:
        qs = qs.filter(post__community__is_private=False)

    if user.is_authenticated:
        qs = qs.annotate(
            is_upvoted=Exists(
                Comment.upvote.through.objects.filter(
                    comment_id=OuterRef("pk"), user_id=user.pk
                )
            ),
            is_downvoted=Exists(
                Comment.downvote.through.objects.filter(
                    comment_id=OuterRef("pk"), user_id=user.pk
                )
            ),
        )
    return qs


class CommentViewSet(ModelViewSet):
    serializer_class = CommentSerializer

    def get_permissions(self):
        if self.action in ("update", "partial_update", "destroy"):
            classes = [IsAuthenticated, IsCommentAuthor]
        elif self.action in ("create", "upvote", "downvote", "accept"):
            classes = [IsAuthenticated]
        else:
            classes = [IsAuthenticatedOrReadOnly]
        return [cls() for cls in classes]

    def get_queryset(self):
        base = annotated_comments(self.request.user)

        if self.action == "list":
            post_id = self.request.query_params.get("post_id")
            if not post_id or not post_id.isdigit():
                raise ValidationError(
                    {"post_id": "A numeric post_id query parameter is required."}
                )
            return (
                base.filter(parent__isnull=True, post_id=post_id)
                .prefetch_related(Prefetch("replies", queryset=base))
                .filter()
            )

        return base.prefetch_related(Prefetch("replies", queryset=base))

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)

    def _reload(self, pk):
        # re-run the annotated queryset so counts/flags reflect the change
        return self.get_queryset().get(pk=pk)

    @transaction.atomic
    def _toggle_vote(self, comment, user, vote_field, opposite_field):
        votes = getattr(comment, vote_field)
        if votes.filter(pk=user.pk).exists():
            votes.remove(user)
        else:
            votes.add(user)
            getattr(comment, opposite_field).remove(user)

    @action(methods=["POST"], detail=True)
    def upvote(self, request, pk=None):
        comment = self.get_object()
        self._toggle_vote(comment, request.user, "upvote", "downvote")
        return Response(self.get_serializer(self._reload(comment.pk)).data)

    @action(methods=["POST"], detail=True)
    def downvote(self, request, pk=None):
        comment = self.get_object()
        self._toggle_vote(comment, request.user, "downvote", "upvote")
        return Response(self.get_serializer(self._reload(comment.pk)).data)

    @action(methods=["POST"], detail=True)
    def accept(self, request, pk=None):
        """Toggle accepted state. Only the post's author may do this."""
        comment = self.get_object()

        if comment.post.author_id != request.user.pk:
            raise PermissionDenied("Only the post author can accept a comment.")
        if comment.parent_id is not None:
            raise ValidationError("Only top-level comments can be accepted.")

        try:
            with transaction.atomic():
                if comment.accepted:
                    comment.accepted = False
                    comment.save()
                else:
                    # un-accept any previously accepted comment on this post
                    Comment.objects.filter(
                        post_id=comment.post_id, accepted=True
                    ).update(accepted=False)
                    comment.accepted = True
                    comment.save()
        except DjangoValidationError as e:
            raise ValidationError(e.messages)

        return Response(self.get_serializer(self._reload(comment.pk)).data)
