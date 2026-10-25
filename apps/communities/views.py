import hashlib
import uuid

from django.core.cache import cache
from django.db import transaction
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from apps.communities.services import (
    COMMUNITY_LIST_CACHE_TTL,
    invalidate_community_list_cache,
)
from apps.posts.services import _list_cache_key

from .models import Category, Community, CommunityMember
from .serializers import (
    CategorySerializer,
    CommunityDetailSerializer,
    CommunitySerializer,
)


class CategoryViewSet(ModelViewSet):
    permission_classes = [IsAuthenticatedOrReadOnly]
    serializer_class = CategorySerializer
    queryset = Category.objects.all()
    lookup_field = "slug"


class CommunityViewSet(ModelViewSet):
    permission_classes = [IsAuthenticatedOrReadOnly]
    serializer_class = CommunitySerializer
    lookup_field = "slug"

    def _wants_my_communities(self) -> bool:
        if self.action != "list":
            return False
        value = self.request.query_params.get("my_communities", "").lower()
        return value in {"true", "1"}

    def get_permissions(self):
        if self._wants_my_communities():
            return [IsAuthenticated()]
        return super().get_permissions()

    def get_queryset(self):
        # Always build a fresh queryset. Never cache querysets themselves.
        qs = Community.objects.select_related("creator", "category")
        if self._wants_my_communities():
            qs = qs.filter(
                members__user=self.request.user,
                members__is_active=True,
            )
        return qs

    def get_serializer_class(self):
        if self.action == "retrieve":
            return CommunityDetailSerializer
        return CommunitySerializer

    # ------------------------------------------------------------------ caching

    def list(self, request, *args, **kwargs):
        key = _list_cache_key(request=request)
        data = cache.get(key)
        if data is not None:  # an empty list is a valid cached value
            return Response(data)

        response = super().list(request, *args, **kwargs)
        cache.set(key, response.data, COMMUNITY_LIST_CACHE_TTL)
        return response

    def perform_create(self, serializer):
        community = serializer.save(creator=self.request.user)

        CommunityMember.objects.get_or_create(
            community=community,
            user=self.request.user,
            defaults={"role": "admin", "is_active": True},
        )
        invalidate_community_list_cache()

    def perform_update(self, serializer):
        serializer.save()
        invalidate_community_list_cache()

    def perform_destroy(self, instance):
        instance.delete()
        invalidate_community_list_cache()

    # ------------------------------------------------------------------ actions

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def join(self, request, slug=None):
        community = self.get_object()

        membership, created = CommunityMember.objects.get_or_create(
            community=community,
            user=request.user,
            defaults={"role": "member", "is_active": True},
        )

        if not created:
            if membership.is_active:
                return Response(
                    {"detail": "You are already a member of this community."},
                    status=status.HTTP_200_OK,
                )

            membership.is_active = True
            membership.role = "member"
            membership.save(update_fields=["is_active", "role"])

        invalidate_community_list_cache()
        return Response(
            {"status": "joined", "role": membership.role, "is_member": True},
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def leave(self, request, slug=None):
        community = self.get_object()

        if community.creator == request.user:
            return Response(
                {"detail": "The creator cannot leave the community."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        membership = community.members.filter(user=request.user).first()
        if not membership:
            return Response(
                {"detail": "You are not a member of this community."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        membership.is_active = False
        membership.save(update_fields=["is_active"])

        invalidate_community_list_cache()
        return Response(
            {"status": "left", "is_member": False}, status=status.HTTP_200_OK
        )
