import hashlib

from django.db import transaction
from django.core.cache import cache
import uuid

COMMUNITY_LIST_CACHE_TTL = 60 * 30  # seconds
COMMUNITY_LIST_VERSION_KEY = "communities:list:version"


def invalidate_community_list_cache() -> None:
    """Call after anything that changes what the community list shows."""
    # Wait for the DB commit so a concurrent request can't re-cache stale rows.
    transaction.on_commit(
        lambda: cache.set(COMMUNITY_LIST_VERSION_KEY, uuid.uuid4().hex, None)
    )


def _list_cache_version() -> str:
    """Current version token for cached community lists.

    Every list cache key includes this token. Changing it makes all old keys
    unreachable at once (they expire on their own), so we never need
    backend-specific "delete by pattern" support.
    """
    return cache.get_or_set(COMMUNITY_LIST_VERSION_KEY, lambda: uuid.uuid4().hex, None)


def _list_cache_key(request):
    user_id = request.user.pk if request.user.is_authenticated else "anon"
    path_hash = hashlib.sha256(request.get_full_path().encode()).hexdigest()
    return f"communities:list:{_list_cache_version()}:{user_id}:{path_hash}"
