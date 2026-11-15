from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from apps.posts.permissions import IsPostAuthorOrReadOnly
from apps.posts.services import (
    POST_LIST_CACHE_TTL,
    cast_vote,
    invalidate_post_list_cache,
    post_list_cache_key,
    retract_vote,
    visible_posts,
)

from .models import PollOption, PollVote, Post, SavedPost
from .serializers import PollOptionSerializer, PostSerializer, SavedPostSerializer


class PostPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100


class PostViewSet(ModelViewSet):
    permission_classes = [IsAuthenticatedOrReadOnly, IsPostAuthorOrReadOnly]
    serializer_class = PostSerializer
    pagination_class = PostPagination
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["post_type", "answered"]
    search_fields = ["title", "content", "author__username", "community__name"]
    ordering_fields = ["score", "created_at"]
    ordering = ("-created_at", "-pk")

    def _my_posts(self) -> bool:
        value = self.request.query_params.get("my_posts", "").lower()
        return value in {"true", "1"}

    def get_permissions(self):
        if self.action == "list" and self._my_posts():
            return [IsAuthenticated()]
        return super().get_permissions()

    def get_queryset(self):
        qs = visible_posts(self.request.user)  # annotated + visibility-filtered
        qs = qs.annotate(score=F("upvote_count") - F("downvote_count"))
        if self.action in {"list", "popular"} and self.request.user.is_authenticated:
            if self.action == "list" and self._my_posts():
                qs = qs.filter(author=self.request.user)
            else:
                qs = qs.filter(
                    Q(in_community=True)
                    | Q(community__creator=self.request.user)
                    | Q(author=self.request.user)
                )
        return qs  # Post.Meta.ordering already sorts newest first

    # ------------------------------------------------------------------ caching

    def list(self, request, *args, **kwargs):
        # Responses contain per-user fields (upvoted, is_saved, drafts), so only
        # anonymous responses are shared. Authenticated users hit the DB.
        if request.user.is_authenticated:
            return super().list(request, *args, **kwargs)

        key = post_list_cache_key(request)
        data = cache.get(key)
        if data is not None:  # an empty list is a valid cached value
            return Response(data)

        response = super().list(request, *args, **kwargs)
        cache.set(key, response.data, POST_LIST_CACHE_TTL)
        return response

    def perform_create(self, serializer):
        with transaction.atomic():
            serializer.save(author=self.request.user)
            invalidate_post_list_cache()

    def perform_update(self, serializer):
        with transaction.atomic():
            serializer.save()
            invalidate_post_list_cache()

    def perform_destroy(self, instance):
        with transaction.atomic():
            instance.delete()
            invalidate_post_list_cache()

    # ------------------------------------------------------------------ voting

    def _toggle_vote(self, post, user, vote_field, opposite_field):
        with transaction.atomic():
            # lock the post row so two requests from one user can't interleave
            Post.objects.select_for_update().get(pk=post.pk)
            votes = getattr(post, vote_field)
            if votes.filter(pk=user.pk).exists():
                votes.remove(user)
            else:
                votes.add(user)
                getattr(post, opposite_field).remove(user)

        # re-run the annotated queryset so counts and flags reflect the change
        fresh = self.get_queryset().get(pk=post.pk)
        return Response(self.get_serializer(fresh).data)

    @action(methods=["POST"], detail=True, permission_classes=[IsAuthenticated])
    def upvote(self, request, pk=None):
        return self._toggle_vote(self.get_object(), request.user, "upvote", "downvote")

    @action(methods=["POST"], detail=True, permission_classes=[IsAuthenticated])
    def downvote(self, request, pk=None):
        return self._toggle_vote(self.get_object(), request.user, "downvote", "upvote")

    @action(
        methods=["GET"],
        detail=False,
        permission_classes=[IsAuthenticated],
        url_path=r"user-posts/(?P<username>[^/]+)",
    )
    def user_posts(self, request, username=None):
        qs = self.get_queryset().filter(author__username=username)
        qs = self.filter_queryset(qs)
        page = self.paginate_queryset(qs)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(qs, many=True)
        return Response(serializer.data)

    @action(methods=["GET"], detail=False, permission_classes=[IsAuthenticated])
    def popular(self, request):
        qs = self.get_queryset().order_by("-score", "-created_at", "-pk")
        page = self.paginate_queryset(qs)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(qs, many=True)
        return Response(serializer.data)


class PollOptionViewSet(viewsets.GenericViewSet):
    """Voting only. Options are created with their post, never on their own."""

    permission_classes = [IsAuthenticated]
    serializer_class = PollOptionSerializer

    def get_queryset(self):
        # only options of posts this user is allowed to see
        return PollOption.objects.select_related("post").filter(
            post__in=visible_posts(self.request.user).values("pk")
        )

    @action(detail=True, methods=["post"])
    def vote(self, request, pk=None):
        option = self.get_object()
        user = request.user

        try:
            already_voted = PollVote.objects.filter(
                option=option, user=user, is_active=True
            ).exists()
            if already_voted:
                retract_vote(
                    user, option.post_id
                )  # clicking your choice again retracts it
            else:
                cast_vote(user, option)  # new vote, or move to a different option
        except DjangoValidationError as error:
            raise ValidationError(error.messages) from error

        active = PollVote.objects.filter(is_active=True)
        return Response(
            {
                "votes": active.filter(option=option).count(),
                "total": active.filter(post_id=option.post_id).count(),
                "voted": active.filter(option=option, user=user).exists(),
            },
            status=status.HTTP_200_OK,
        )


class SavedPostViewSet(ModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = SavedPostSerializer
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        return SavedPost.objects.filter(user=self.request.user).select_related(
            "post", "post__author", "post__community", "user"
        )

    def perform_create(self, serializer):
        try:
            with transaction.atomic():
                serializer.save(user=self.request.user)
        except IntegrityError as error:  # race between validate and insert
            raise ValidationError({"post_id": "This post is already saved."}) from error

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        headers = self.get_success_headers(serializer.data)
        data = serializer.data.copy()
        data["saved"] = True
        return Response(data, status=status.HTTP_201_CREATED, headers=headers)

    def destroy(self, request, *args, **kwargs):
        # pk is the *post* id here (as your client uses it), scoped to the caller
        pk = str(self.kwargs["pk"])
        if pk.isdigit():
            SavedPost.objects.filter(user=request.user, post_id=int(pk)).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)  # idempotent
