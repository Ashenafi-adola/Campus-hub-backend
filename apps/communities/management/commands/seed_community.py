"""
Seed the Community table with hundreds of realistic campus communities.

Place this file at:
    <your_app>/management/commands/seed_communities.py
(and make sure both `management/` and `management/commands/` contain an
empty `__init__.py`).

Usage:
    python manage.py seed_communities                    # 300 communities
    python manage.py seed_communities --count 500
    python manage.py seed_communities --members 25       # up to 25 members each
    python manage.py seed_communities --clear            # remove previously seeded data first
    python manage.py seed_communities --seed 7           # reproducible output

Notes:
    * Idempotent: communities whose name already exists are skipped.
    * Seeded users are named `seed_user_N` so `--clear` can find them.
    * Change the import below to match your app's name.
"""

import random

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from apps.communities.models import (
    Category,
    Community,
    CommunityMember,
)  # <- adjust app name

User = get_user_model()

SEED_USER_PREFIX = "seed_user_"

# category -> list of topics
TOPICS = {
    "Academics": [
        "Mathematics",
        "Physics",
        "Chemistry",
        "Biology",
        "Computer Science",
        "Data Science",
        "Artificial Intelligence",
        "Cybersecurity",
        "Economics",
        "Psychology",
        "Sociology",
        "Political Science",
        "History",
        "Philosophy",
        "Linguistics",
        "Statistics",
        "Astronomy",
        "Geology",
        "Environmental Science",
        "Public Health",
    ],
    "Engineering & Tech": [
        "Robotics",
        "Web Development",
        "Mobile Apps",
        "Game Development",
        "Open Source",
        "Cloud Computing",
        "Electronics",
        "Embedded Systems",
        "3D Printing",
        "Drone",
        "Blockchain",
        "Machine Learning",
        "DevOps",
        "UI/UX Design",
        "Civil Engineering",
        "Mechanical Engineering",
        "Electrical Engineering",
        "Renewable Energy",
        "Competitive Programming",
        "Hackathon",
    ],
    "Arts & Culture": [
        "Photography",
        "Film",
        "Theatre",
        "Poetry",
        "Creative Writing",
        "Painting",
        "Sketching",
        "Pottery",
        "Fashion",
        "Calligraphy",
        "Anime",
        "Comics",
        "Stand-up Comedy",
        "Dance",
        "Choir",
        "Orchestra",
        "Hip Hop",
        "Jazz",
        "Podcasting",
        "Journalism",
    ],
    "Sports & Fitness": [
        "Football",
        "Basketball",
        "Volleyball",
        "Tennis",
        "Table Tennis",
        "Badminton",
        "Swimming",
        "Running",
        "Cycling",
        "Hiking",
        "Rock Climbing",
        "Yoga",
        "Martial Arts",
        "Chess",
        "Esports",
        "Cricket",
        "Athletics",
        "Gym",
        "Boxing",
        "Frisbee",
    ],
    "Career & Business": [
        "Entrepreneurship",
        "Startup",
        "Marketing",
        "Finance",
        "Investing",
        "Consulting",
        "Product Management",
        "Freelancing",
        "Public Speaking",
        "Debate",
        "Resume Building",
        "Internship",
        "Women in Tech",
        "Leadership",
        "Networking",
        "Sales",
        "Accounting",
        "Supply Chain",
        "Real Estate",
        "Agribusiness",
    ],
    "Community & Social": [
        "Volunteering",
        "Environmental Action",
        "Mental Wellness",
        "Peer Tutoring",
        "Language Exchange",
        "Cooking",
        "Board Games",
        "Book",
        "Travel",
        "Gardening",
        "Mentorship",
        "International Students",
        "First-Year Students",
        "Alumni",
        "Faith & Spirituality",
        "Charity",
        "Blood Donation",
        "Campus Cleanup",
        "Study Abroad",
        "Roommates",
    ],
}

SUFFIXES = [
    "Club",
    "Society",
    "Community",
    "Circle",
    "Collective",
    "Hub",
    "Network",
    "Guild",
]

DESCRIPTION_TEMPLATES = [
    "A welcoming space for students passionate about {topic}. Share ideas, ask questions and meet people who love it as much as you do.",
    "The {topic} {suffix} brings together beginners and experts for weekly discussions, projects and events.",
    "Connect with fellow {topic} enthusiasts on campus. We organise workshops, meetups and collaborations throughout the semester.",
    "Learn, build and grow together. Our {topic} {suffix} is open to every student, whatever your level.",
    "Your go-to place for everything {topic}: resources, announcements, events and good company.",
]

RULES_POOL = [
    "Be respectful to every member",
    "No spam or self-promotion",
    "Keep discussions on topic",
    "No harassment or hate speech",
    "Share credit when posting others' work",
    "Use clear titles for your posts",
    "No sharing of private information",
    "Help newcomers feel welcome",
    "Follow campus code of conduct",
    "Report issues to moderators",
]


class Command(BaseCommand):
    help = "Seed categories, communities and memberships with sample data."

    def add_arguments(self, parser):
        parser.add_argument(
            "--count",
            type=int,
            default=300,
            help="Number of communities to create (default 300)",
        )
        parser.add_argument(
            "--members",
            type=int,
            default=15,
            help="Max extra members per community (default 15)",
        )
        parser.add_argument(
            "--users",
            type=int,
            default=60,
            help="Number of seed users to ensure exist (default 60)",
        )
        parser.add_argument(
            "--clear",
            action="store_true",
            help="Delete previously seeded users (and their communities) first",
        )
        parser.add_argument(
            "--seed", type=int, default=None, help="Random seed for reproducible output"
        )

    @transaction.atomic
    def handle(self, *args, **opts):
        if opts["seed"] is not None:
            random.seed(opts["seed"])

        if opts["clear"]:
            self._clear()

        categories = self._ensure_categories()
        users = self._ensure_users(opts["users"])
        communities = self._create_communities(opts["count"], categories, users)
        members_created = self._create_memberships(communities, users, opts["members"])

        self.stdout.write(
            self.style.SUCCESS(
                f"Done: {len(communities)} communities, {members_created} memberships created."
            )
        )

    # ------------------------------------------------------------------ helpers

    def _clear(self):
        # Communities (and memberships) cascade-delete with their seed creators.
        deleted, _ = User.objects.filter(username__startswith=SEED_USER_PREFIX).delete()
        self.stdout.write(self.style.WARNING(f"Cleared {deleted} seeded objects."))

    def _ensure_categories(self):
        categories = {}
        for name in TOPICS:
            cat, _ = Category.objects.get_or_create(
                name=name,
                defaults={"description": f"Communities related to {name.lower()}."},
            )
            categories[name] = cat
        return categories

    def _ensure_users(self, n):
        existing = {
            u.username: u
            for u in User.objects.filter(username__startswith=SEED_USER_PREFIX)
        }
        users = list(existing.values())
        for i in range(1, n + 1):
            username = f"{SEED_USER_PREFIX}{i}"
            if username in existing:
                continue
            user = User(username=username, email=f"{username}@example.com")
            user.set_unusable_password()
            users.append(user)
        new_users = [u for u in users if u.pk is None]
        if new_users:
            User.objects.bulk_create(new_users)
        return list(User.objects.filter(username__startswith=SEED_USER_PREFIX))

    def _create_communities(self, count, categories, users):
        existing_names = set(Community.objects.values_list("name", flat=True))
        used_slugs = set(Community.objects.values_list("slug", flat=True))

        # Build every possible (category, topic, suffix) combo, shuffle, take what we need.
        combos = [
            (cat, topic, suffix)
            for cat, topics in TOPICS.items()
            for topic in topics
            for suffix in SUFFIXES
        ]
        random.shuffle(combos)

        to_create = []
        for cat_name, topic, suffix in combos:
            if len(to_create) >= count:
                break
            name = f"{topic} {suffix}"
            if name in existing_names:
                continue
            existing_names.add(name)

            base = slugify(name)[:240] or "community"
            slug, n = base, 2
            while slug in used_slugs:
                slug = f"{base}-{n}"
                n += 1
            used_slugs.add(slug)

            to_create.append(
                Community(
                    name=name,
                    slug=slug,
                    description=random.choice(DESCRIPTION_TEMPLATES).format(
                        topic=topic, suffix=suffix
                    ),
                    creator=random.choice(users),
                    category=categories[cat_name],
                    is_private=random.random() < 0.15,
                    is_active=random.random() < 0.95,
                    is_featured=random.random() < 0.05,
                    member_limit=random.choice([None, None, None, 50, 100, 250, 500]),
                    rules=random.sample(RULES_POOL, k=random.randint(2, 5)),
                )
            )

        if len(to_create) < count:
            self.stdout.write(
                self.style.WARNING(
                    f"Only {len(to_create)} unique names available (requested {count}). "
                    "Add more topics/suffixes for more."
                )
            )

        # `color` default and auto_now fields are applied automatically.
        Community.objects.bulk_create(to_create, batch_size=200)
        return list(Community.objects.filter(slug__in=[c.slug for c in to_create]))

    def _create_memberships(self, communities, users, max_members):
        memberships = []
        for community in communities:
            # creator is always an active admin
            memberships.append(
                CommunityMember(
                    community=community, user_id=community.creator_id, role="admin"
                )
            )

            cap = community.member_limit or (max_members + 1)
            extra = random.randint(0, min(max_members, max(cap - 1, 0)))
            others = [u for u in users if u.pk != community.creator_id]
            for user in random.sample(others, k=min(extra, len(others))):
                role = random.choices(
                    ["member", "moderator", "admin"], weights=[90, 8, 2]
                )[0]
                memberships.append(
                    CommunityMember(
                        community=community,
                        user=user,
                        role=role,
                        is_active=random.random() < 0.92,
                    )
                )

        CommunityMember.objects.bulk_create(
            memberships, batch_size=500, ignore_conflicts=True
        )
        return len(memberships)
