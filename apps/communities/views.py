from django.core.cache import cache
from django.db import transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.permissions import (
    SAFE_METHODS,
    BasePermission,
    IsAuthenticated,
    IsAuthenticatedOrReadOnly,
)
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from apps.communities.services import (
    COMMUNITY_LIST_CACHE_TTL,
    _list_cache_key,
    annotated_communities,  # the helper from the previous message; put it in services.py
    invalidate_community_list_cache,
)

from .models import Category, Community, CommunityMember
from .serializers import (
    CategorySerializer,
    CommunityDetailSerializer,
    CommunitySerializer,
)


class IsCommunityManagerOrReadOnly(BasePermission):
    """Managers (creator/admin/moderator) can edit; only the creator can delete."""

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        if view.action == "destroy":
            return obj.creator_id == request.user.pk
        return obj.can_manage(request.user)


class CategoryViewSet(ModelViewSet):
    permission_classes = [IsAuthenticatedOrReadOnly]
    serializer_class = CategorySerializer
    queryset = Category.objects.all()
    lookup_field = "slug"
    # NOTE: any logged-in user can still create/edit/delete categories.
    # Consider IsAdminUser for unsafe methods.


class CommunityViewSet(ModelViewSet):
    serializer_class = CommunitySerializer
    lookup_field = "slug"

    def _wants_my_communities(self) -> bool:
        if self.action != "list":
            return False
        value = self.request.query_params.get("my_communities", "").lower()
        return value in {"true", "1"}

    def get_permissions(self):
        if self.action in {"update", "partial_update", "destroy"}:
            classes = [IsAuthenticated, IsCommunityManagerOrReadOnly]
        elif self.action in {"create", "join", "leave"} or self._wants_my_communities():
            classes = [IsAuthenticated]
        else:
            classes = [IsAuthenticatedOrReadOnly]
        return [cls() for cls in classes]

    def get_queryset(self):
        user = self.request.user
        qs = annotated_communities(user)

        if not user.is_authenticated:
            return qs.filter(is_private=False, is_active=True)

        if self._wants_my_communities():
            return qs.filter(user_is_member=True, is_active=True)

        # public + active, or any community the user is an active member of
        return qs.filter(Q(is_private=False, is_active=True) | Q(user_is_member=True))

    def get_serializer_class(self):
        if self.action == "retrieve":
            return CommunityDetailSerializer
        return CommunitySerializer

    # ------------------------------------------------------------------ caching

    def list(self, request, *args, **kwargs):
        # The list payload contains per-user fields (is_member, can_manage),
        # so only anonymous responses are shared via the cache.
        if request.user.is_authenticated:
            return super().list(request, *args, **kwargs)

        key = _list_cache_key(request=request)  # must include the full query string
        data = cache.get(key)
        if data is not None:  # an empty list is a valid cached value
            return Response(data)

        response = super().list(request, *args, **kwargs)
        cache.set(key, response.data, COMMUNITY_LIST_CACHE_TTL)
        return response

    def perform_create(self, serializer):
        with transaction.atomic():
            community = serializer.save(creator=self.request.user)
            CommunityMember.objects.create(
                community=community,
                user=self.request.user,
                role="admin",
                is_active=True,
            )
            transaction.on_commit(invalidate_community_list_cache)

    def perform_update(self, serializer):
        with transaction.atomic():
            serializer.save()
            transaction.on_commit(invalidate_community_list_cache)

    def perform_destroy(self, instance):
        with transaction.atomic():
            instance.delete()
            transaction.on_commit(invalidate_community_list_cache)

    # ------------------------------------------------------------------ actions

    @action(detail=True, methods=["post"])
    def join(self, request, slug=None):
        community = self.get_object()  # 404 for private communities the user can't see

        with transaction.atomic():
            # Lock a plain (un-annotated) row: FOR UPDATE can't be combined with
            # the aggregate annotations from get_queryset().
            locked = Community.objects.select_for_update().get(pk=community.pk)

            membership = CommunityMember.objects.filter(
                community=locked, user=request.user
            ).first()

            if membership and membership.is_active:
                return Response(
                    {"detail": "You are already a member of this community."},
                    status=status.HTTP_200_OK,
                )

            if (
                locked.member_limit is not None
                and locked.member_count >= locked.member_limit
            ):
                return Response(
                    {"detail": "This community has reached its member limit."},
                    status=status.HTTP_409_CONFLICT,
                )

            if membership:
                membership.is_active = True
                membership.role = "member"
                membership.save(update_fields=["is_active", "role"])
            else:
                membership = CommunityMember.objects.create(
                    community=locked, user=request.user, role="member", is_active=True
                )

            transaction.on_commit(invalidate_community_list_cache)

        return Response(
            {"status": "joined", "role": membership.role, "is_member": True},
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"])
    def leave(self, request, slug=None):
        community = self.get_object()

        if community.creator_id == request.user.pk:
            return Response(
                {"detail": "The creator cannot leave the community."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            membership = (
                CommunityMember.objects.select_for_update()
                .filter(community=community, user=request.user, is_active=True)
                .first()
            )
            if not membership:
                return Response(
                    {"detail": "You are not a member of this community."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            membership.is_active = False
            membership.save(update_fields=["is_active"])
            transaction.on_commit(invalidate_community_list_cache)

        return Response(
            {"status": "left", "is_member": False}, status=status.HTTP_200_OK
        )
