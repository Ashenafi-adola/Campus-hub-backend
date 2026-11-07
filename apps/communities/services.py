import hashlib
import uuid
from urllib.parse import urlencode

from django.core.cache import cache
from django.db import transaction
from django.db.models import (
    BooleanField,
    Case,
    Count,
    Exists,
    OuterRef,
    Q,
    Value,
    When,
)

from .models import Community, CommunityMember

COMMUNITY_LIST_CACHE_TTL = 60 * 30  # seconds
COMMUNITY_LIST_VERSION_KEY = "communities:list:version"

# query params that actually change the list output
LIST_CACHE_PARAMS = ("page", "page_size", "search", "category", "ordering")


def invalidate_community_list_cache() -> None:
    """Call after anything that changes what the community list shows."""
    # Deferred until commit so a concurrent request can't re-cache stale rows.
    # Outside a transaction, on_commit runs immediately.
    transaction.on_commit(
        lambda: cache.set(COMMUNITY_LIST_VERSION_KEY, uuid.uuid4().hex, None)
    )


def _list_cache_version() -> str:
    return cache.get_or_set(COMMUNITY_LIST_VERSION_KEY, lambda: uuid.uuid4().hex, None)


def _list_cache_key(request) -> str:
    user_id = request.user.pk if request.user.is_authenticated else "anon"
    # Only whitelisted params, sorted, so junk params can't create new entries.
    params = sorted(
        (k, v) for k, v in request.query_params.items() if k in LIST_CACHE_PARAMS
    )
    query_hash = hashlib.sha256(urlencode(params).encode()).hexdigest()
    return f"communities:list:{_list_cache_version()}:{user_id}:{query_hash}"


def annotated_communities(user):
    """Community queryset with count/membership/manage flags precomputed."""
    qs = Community.objects.select_related("creator", "category").annotate(
        active_member_count=Count(
            "members", filter=Q(members__is_active=True), distinct=True
        )
    )

    if not user.is_authenticated:
        return qs.annotate(
            user_is_member=Value(False, output_field=BooleanField()),
            user_can_manage=Value(False, output_field=BooleanField()),
        )

    mine = CommunityMember.objects.filter(
        community_id=OuterRef("pk"), user_id=user.pk, is_active=True
    )
    return qs.annotate(
        user_is_member=Exists(mine),
        user_can_manage=Case(
            When(creator_id=user.pk, then=Value(True)),
            default=Exists(mine.filter(role__in=["admin", "moderator"])),
            output_field=BooleanField(),
        ),
    )
