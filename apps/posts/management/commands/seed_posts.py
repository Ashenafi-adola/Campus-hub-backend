"""
Seed the Post tables (Post, PollOption, PollVote, up/down votes, SavedPost).

Place this file at:
    <your_posts_app>/management/commands/seed_posts.py

Run `seed_communities` first: posts are only created in communities that
have active members, and authors/voters are picked from those members.

Usage:
    python manage.py seed_posts                       # 1500 posts
    python manage.py seed_posts --count 3000
    python manage.py seed_posts --clear --seed 7      # wipe seeded posts, reproducible
    python manage.py seed_posts --image-placeholder posts/image/placeholder.jpg

Notes:
    * Image posts need a file path. They are only generated if you pass
      --image-placeholder (a path relative to MEDIA_ROOT that really exists,
      otherwise image URLs will 404). Without it, image posts are skipped.
    * bulk_create() bypasses Post.save()/full_clean(), so this script makes
      sure every row satisfies Post.clean() on its own (non-empty title,
      question content, poll_length > 0).
    * `--clear` deletes posts written by users named `seed_user_*`
      (the users created by seed_communities).
"""

import random
from collections import defaultdict
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.communities.models import Community, CommunityMember  # <- adjust app names
from apps.posts.models import (
    Post,
    PollOption,
    PollVote,
    SavedPost,
)  # <- adjust app names

SEED_USER_PREFIX = "seed_user_"

# ---------------------------------------------------------------- text pools

DISCUSSION_TITLES = [
    "What got you into {topic}?",
    "Anyone else struggling with {topic} this semester?",
    "Best resources for learning {topic}?",
    "Let's talk about the future of {topic}",
    "Unpopular opinions about {topic}",
    "{topic} meetup this week, who's in?",
    "How do you balance {topic} with your coursework?",
    "Hot take: {topic} is more useful than people think",
    "Show us your {topic} setup",
    "Looking for a {topic} study partner",
    "Introduce yourself and your {topic} interests!",
    "Lessons I learned from a year of {topic}",
]

DISCUSSION_BODIES = [
    "I've been thinking about this for a while and wanted to hear what the rest of you think. "
    "I'm fairly new to {topic} on campus, so any perspective is welcome.",
    "Quick thread to get a conversation going. Share your experience with {topic}, what worked, what didn't, "
    "and what you wish you'd known earlier.",
    "A few of us were chatting after class about {topic} and thought it'd be great to open it up to everyone here. "
    "Drop your thoughts below!",
    "Starting this thread so we can collect ideas around {topic}. "
    "No wrong answers, just be kind and constructive.",
]

QUESTION_TITLES = [
    "How do I get started with {topic}?",
    "Is {topic} worth spending time on as a first-year?",
    "Can someone explain the basics of {topic}?",
    "What's the best way to practise {topic} regularly?",
    "Does anyone have notes or past material for {topic}?",
    "Which {topic} project should a beginner try first?",
    "How do you stay motivated with {topic}?",
    "Who can mentor me in {topic}?",
    "What tools do you recommend for {topic}?",
    "Any tips for {topic} before exams or events?",
]

QUESTION_BODIES = [
    "I'm trying to get better at {topic} but I'm not sure where to focus. "
    "I've tried a few things on my own without much success. What would you recommend?",
    "Hi everyone, I'm fairly new here. I have some free time this term and want to dive into {topic}. "
    "What would you do if you were starting again?",
    "I keep running into the same problems with {topic}. If you've solved something similar, "
    "I'd really appreciate a pointer in the right direction.",
    "Looking for honest advice from people with more experience in {topic}. "
    "Thanks in advance!",
]

ANSWERED_NOTE = "\n\nEdit: thanks all, this is solved."

POLL_TITLES = [
    "When should we hold the next {topic} session?",
    "What should the {topic} group focus on next?",
    "Pick a venue for the {topic} meetup",
    "How often should we meet for {topic}?",
    "Which {topic} format do you prefer?",
]

POLL_OPTION_SETS = [
    ["Weekday mornings", "Weekday afternoons", "Weekday evenings", "Weekends"],
    ["Workshops", "Guest speakers", "Group projects", "Casual meetups"],
    ["Library", "Student center", "Online", "Outdoors"],
    ["Weekly", "Every two weeks", "Monthly"],
    ["Yes", "No", "Not sure yet"],
    ["In person", "Online", "Hybrid"],
]

IMAGE_TITLES = [
    "Photos from our last {topic} event",
    "Check out what we built in {topic}",
    "Throwback to the {topic} showcase",
    "Meetup highlights: {topic}",
]

GENERIC_TAGS = [
    "beginner",
    "help",
    "resources",
    "events",
    "projects",
    "tips",
    "campus",
    "study",
    "discussion",
    "announcement",
    "advice",
    "career",
]


class Command(BaseCommand):
    help = "Seed posts, polls, votes and saved posts for existing communities."

    def add_arguments(self, parser):
        parser.add_argument(
            "--count",
            type=int,
            default=1500,
            help="Number of posts to create (default 1500)",
        )
        parser.add_argument(
            "--max-votes",
            type=int,
            default=30,
            help="Rough cap on up/down voters per post (default 30)",
        )
        parser.add_argument(
            "--saved-ratio",
            type=float,
            default=0.15,
            help="Fraction of posts that get saved by someone (default 0.15)",
        )
        parser.add_argument(
            "--days",
            type=int,
            default=90,
            help="Spread created_at over this many past days (default 90)",
        )
        parser.add_argument(
            "--image-placeholder",
            type=str,
            default=None,
            help="ImageField path (relative to MEDIA_ROOT) to use for image posts. Omit to skip image posts.",
        )
        parser.add_argument(
            "--clear", action="store_true", help="Delete previously seeded posts first"
        )
        parser.add_argument(
            "--seed", type=int, default=None, help="Random seed for reproducible output"
        )

    @transaction.atomic
    def handle(self, *args, **opts):
        if opts["seed"] is not None:
            random.seed(opts["seed"])

        if opts["clear"]:
            deleted, _ = Post.objects.filter(
                author__username__startswith=SEED_USER_PREFIX
            ).delete()
            self.stdout.write(self.style.WARNING(f"Cleared {deleted} seeded objects."))

        members_by_community = self._load_members()
        if not members_by_community:
            raise CommandError(
                "No active communities with active members found. Run `seed_communities` first."
            )

        communities = {
            c.pk: c
            for c in Community.objects.filter(pk__in=members_by_community.keys())
        }
        community_ids = list(members_by_community.keys())
        weights = [len(members_by_community[cid]) for cid in community_ids]

        types, type_weights = ["discussion", "question", "poll"], [40, 40, 12]
        if opts["image_placeholder"]:
            types.append("image")
            type_weights.append(8)

        now = timezone.now()
        posts, meta = [], []
        for _ in range(opts["count"]):
            cid = random.choices(community_ids, weights=weights)[0]
            community = communities[cid]
            author_id = random.choice(members_by_community[cid])
            post_type = random.choices(types, weights=type_weights)[0]
            topic = community.name.rsplit(" ", 1)[0]

            post = self._build_post(
                post_type, community, author_id, topic, opts["image_placeholder"]
            )
            created_at = now - timedelta(
                days=random.uniform(0, opts["days"]),
            )
            posts.append(post)
            meta.append((created_at, cid))

        Post.objects.bulk_create(posts, batch_size=500)

        # auto_now_add forces created_at = now on insert, so backdate afterwards.
        # bulk_update does not touch updated_at (auto_now only fires in save()).
        for post, (created_at, _) in zip(posts, meta):
            post.created_at = created_at
        Post.objects.bulk_update(posts, ["created_at"], batch_size=500)

        poll_count = self._create_polls(posts, meta, members_by_community)
        vote_count = self._create_votes(
            posts, meta, members_by_community, opts["max_votes"]
        )
        saved_count = self._create_saved(
            posts, meta, members_by_community, opts["saved_ratio"]
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"Done: {len(posts)} posts, {poll_count} poll votes, "
                f"{vote_count} up/down votes, {saved_count} saved posts."
            )
        )

    # ------------------------------------------------------------------ data

    def _load_members(self):
        rows = CommunityMember.objects.filter(
            is_active=True, community__is_active=True
        ).values_list("community_id", "user_id")
        mapping = defaultdict(list)
        for community_id, user_id in rows:
            mapping[community_id].append(user_id)
        return dict(mapping)

    def _tags_for(self, topic):
        tags = {slugify(topic)[:50]} if slugify(topic) else set()
        tags.update(random.sample(GENERIC_TAGS, k=random.randint(0, 3)))
        return sorted(tags)

    def _build_post(self, post_type, community, author_id, topic, image_placeholder):
        status = random.choices(["published", "draft", "archived"], weights=[88, 7, 5])[
            0
        ]
        kwargs = dict(
            author_id=author_id,
            community=community,
            post_type=post_type,
            status=status,
            tags=self._tags_for(topic),
        )

        if post_type == "discussion":
            kwargs["title"] = random.choice(DISCUSSION_TITLES).format(topic=topic)
            kwargs["content"] = random.choice(DISCUSSION_BODIES).format(topic=topic)

        elif post_type == "question":
            answered = random.random() < 0.35
            body = random.choice(QUESTION_BODIES).format(topic=topic)
            kwargs["title"] = random.choice(QUESTION_TITLES).format(topic=topic)
            kwargs["content"] = body + (ANSWERED_NOTE if answered else "")
            kwargs["answered"] = answered

        elif post_type == "poll":
            kwargs["title"] = random.choice(POLL_TITLES).format(topic=topic)
            kwargs["content"] = random.choice(["", "Vote below!", "Help us decide."])
            kwargs["poll_length"] = random.choice(
                [
                    timedelta(hours=12),
                    timedelta(days=1),
                    timedelta(days=3),
                    timedelta(days=7),
                    timedelta(days=14),
                ]
            )

        else:  # image
            kwargs["title"] = random.choice(IMAGE_TITLES).format(topic=topic)
            kwargs["content"] = "Some highlights for everyone who couldn't make it."
            kwargs["image1"] = image_placeholder

        kwargs["title"] = kwargs["title"][:200]
        return Post(**kwargs)

    # ------------------------------------------------------------------ polls

    def _create_polls(self, posts, meta, members_by_community):
        poll_posts = [(p, m) for p, m in zip(posts, meta) if p.post_type == "poll"]
        if not poll_posts:
            return 0

        options, option_post = [], []
        for post, _ in poll_posts:
            labels = random.choice(POLL_OPTION_SETS)
            for (
                text
            ) in (
                labels
            ):  # sets contain unique labels, so the (post, text) constraint holds
                options.append(PollOption(post=post, text=text))
        PollOption.objects.bulk_create(options, batch_size=500)

        options_by_post = defaultdict(list)
        for opt in options:
            options_by_post[opt.post_id].append(opt)

        votes = []
        for post, (_, cid) in poll_posts:
            members = members_by_community[cid]
            voters = random.sample(members, k=min(len(members), random.randint(0, 25)))
            for user_id in voters:
                option = random.choice(options_by_post[post.pk])
                # post_id must be set by hand: bulk_create skips PollVote.save()
                votes.append(
                    PollVote(
                        post_id=post.pk,
                        option=option,
                        user_id=user_id,
                        is_active=random.random() < 0.97,
                    )
                )
        PollVote.objects.bulk_create(votes, batch_size=1000, ignore_conflicts=True)
        return len(votes)

    # ------------------------------------------------------------------ votes

    def _create_votes(self, posts, meta, members_by_community, max_votes):
        UpThrough = Post.upvote.through
        DownThrough = Post.downvote.through
        ups, downs = [], []

        for post, (_, cid) in zip(posts, meta):
            members = members_by_community[cid]
            # skewed: most posts get a few votes, a few get many
            n = min(len(members), max_votes, int(random.expovariate(1 / 6)))
            if n <= 0:
                continue
            voters = random.sample(members, k=n)
            for user_id in voters:
                # a user is either an upvoter or a downvoter, never both
                if random.random() < 0.85:
                    ups.append(UpThrough(post_id=post.pk, user_id=user_id))
                else:
                    downs.append(DownThrough(post_id=post.pk, user_id=user_id))

        UpThrough.objects.bulk_create(ups, batch_size=1000, ignore_conflicts=True)
        DownThrough.objects.bulk_create(downs, batch_size=1000, ignore_conflicts=True)
        return len(ups) + len(downs)

    # ------------------------------------------------------------------ saves

    def _create_saved(self, posts, meta, members_by_community, ratio):
        saved = []
        for post, (_, cid) in zip(posts, meta):
            if random.random() >= ratio:
                continue
            members = members_by_community[cid]
            for user_id in random.sample(
                members, k=min(len(members), random.randint(1, 4))
            ):
                saved.append(SavedPost(post_id=post.pk, user_id=user_id))
        SavedPost.objects.bulk_create(saved, batch_size=1000, ignore_conflicts=True)
        return len(saved)
