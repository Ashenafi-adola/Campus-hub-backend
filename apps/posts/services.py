import hashlib

from django.db import transaction
from django.core.cache import cache
import uuid
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Prefetch, Q

from apps.communities.models import CommunityMember

from .models import PollOption, PollVote, Post, SavedPost

POST_LIST_VERSION_KEY = "posts:list:version"
POST_LIST_CACHE_TTL = 60 * 60

POST_LIST_CACHE_TTL = 30  # seconds
POST_LIST_VERSION_KEY = "posts:list:version"


def invalidate_post_list_cache() -> None:
    # deferred until commit so a concurrent request can't re-cache stale rows
    transaction.on_commit(
        lambda: cache.set(POST_LIST_VERSION_KEY, uuid.uuid4().hex, None)
    )


def post_list_cache_key(request) -> str:
    version = cache.get_or_set(POST_LIST_VERSION_KEY, lambda: uuid.uuid4().hex, None)
    # every query param counts: my_posts, community, post_type, page, ...
    params = "&".join(f"{k}={v}" for k, v in sorted(request.query_params.items()))
    return f"posts:list:{version}:{hashlib.sha256(params.encode()).hexdigest()}"


@transaction.atomic
def retract_vote(user, post_id):
    """Deactivate the user's vote in a poll (only while the poll is open)."""
    post = Post.objects.select_for_update().get(pk=post_id)
    if not post.is_poll_open:
        raise ValidationError("This poll has closed.")
    PollVote.objects.filter(post=post, user=user).update(is_active=False)


@transaction.atomic
def cast_vote(user, option):
    """Cast or change a user's vote in a poll. One vote per (post, user)."""
    # Locking the post row serializes concurrent votes on the same poll.
    post = Post.objects.select_for_update().get(pk=option.post_id)

    if post.post_type != "poll" or post.status != "published":
        raise ValidationError("This post is not an active poll.")
    if not post.is_poll_open:
        raise ValidationError("This poll has closed.")

    vote, _ = PollVote.objects.update_or_create(
        post=post, user=user, defaults={"option": option, "is_active": True}
    )
    return vote


def annotated_posts(user):
    """Posts with counts and per-user flags precomputed (no N+1 in the serializer)."""
    qs = Post.objects.select_related("author", "community").annotate(
        upvote_count=Count("upvote", distinct=True),
        downvote_count=Count("downvote", distinct=True),
        comment_total=Count("comment", distinct=True),
    )
    options = PollOption.objects.annotate(
        active_votes=Count("option_votes", filter=Q(option_votes__is_active=True))
    )

    if user.is_authenticated:
        qs = qs.annotate(
            user_upvoted=Exists(
                Post.upvote.through.objects.filter(
                    post_id=OuterRef("pk"), user_id=user.pk
                )
            ),
            user_downvoted=Exists(
                Post.downvote.through.objects.filter(
                    post_id=OuterRef("pk"), user_id=user.pk
                )
            ),
            user_saved=Exists(
                SavedPost.objects.filter(post_id=OuterRef("pk"), user_id=user.pk)
            ),
        )
        options = options.annotate(
            user_voted=Exists(
                PollVote.objects.filter(
                    option_id=OuterRef("pk"), user_id=user.pk, is_active=True
                )
            )
        )

    return qs.prefetch_related(Prefetch("poll_options", queryset=options))


def visible_posts(user):
    """annotated_posts restricted to what this user is allowed to read.

    Visible: published posts in active communities that are public or that the
    user belongs to, plus the user's own posts (so authors can see drafts).
    """
    qs = annotated_posts(user)
    public = Q(
        status="published",
        community__is_active=True,
        community__is_private=False,
    )

    if not user.is_authenticated:
        return qs.filter(public)

    qs = qs.annotate(
        in_community=Exists(
            CommunityMember.objects.filter(
                community_id=OuterRef("community_id"),
                user_id=user.pk,
                is_active=True,
            )
        )
    )
    member_visible = Q(status="published", community__is_active=True, in_community=True)
    return qs.filter(public | member_visible | Q(author_id=user.pk))


def invalidate_community_list_cache():
    transaction.on_commit(lambda: cache.set("posts", uuid.uuid4().hex, None))


def _list_cache_version():
    return cache.get_or_set("posts", lambda: uuid.uuid4().hex, None)


def _list_cache_key(request):
    user_id = request.user.pk if request.user.is_authenticated else "anon"
    path_hash = hashlib.sha256(request.get_full_path().encode()).hexdigest()
    return f"posts:list:{_list_cache_version()}:{user_id}:{path_hash}"
