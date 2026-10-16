from rest_framework import status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet
from .models import Community, CommunityMember, Category
from .serializers import (
    CommunitySerializer,
    CommunityDetailSerializer,
    CategorySerializer,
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

    def get_permissions(self):
        my_communities = self.request.query_params.get("my_communities", "").lower()
        if self.action == "list" and my_communities in {"true", "1"}:
            return [IsAuthenticated()]
        return super().get_permissions()

    def get_queryset(self):
        qs = Community.objects.select_related("creator", "category").all()
        my_communities = self.request.query_params.get("my_communities", "").lower()
        if my_communities in {"true", "1"}:
            qs = qs.filter(
                members__user=self.request.user,
                members__is_active=True,
            )
        return qs

    def get_serializer_class(self):
        if self.action == "retrieve":
            return CommunityDetailSerializer
        return CommunitySerializer

    def perform_create(self, serializer):
        community = serializer.save(creator=self.request.user)

        CommunityMember.objects.get_or_create(
            community=community,
            user=self.request.user,
            defaults={"role": "admin", "is_active": True},
        )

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

        return Response(
            {"status": "left", "is_member": False}, status=status.HTTP_200_OK
        )
