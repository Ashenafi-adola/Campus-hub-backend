import hashlib

from django.db import transaction
from django.core.cache import cache
import uuid

POST_LIST_VERSION_KEY = "posts:list:version"
POST_LIST_CACHE_TTL = 60 * 60


def invalidate_community_list_cache():
    transaction.on_commit(lambda: cache.set("posts", uuid.uuid4().hex, None))


def _list_cache_version():
    return cache.get_or_set("posts", lambda: uuid.uuid4().hex, None)


def _list_cache_key(request):
    user_id = request.user.pk if request.user.is_authenticated else "anon"
    path_hash = hashlib.sha256(request.get_full_path().encode()).hexdigest()
    return f"posts:list:{_list_cache_version()}:{user_id}:{path_hash}"
