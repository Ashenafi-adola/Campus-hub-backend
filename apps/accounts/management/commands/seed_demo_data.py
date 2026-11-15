"""
Seed the User, UserProfile and UserSettings tables.

Place this file at:
    <your_users_app>/management/commands/seed_users.py

Run this FIRST, before `seed_communities` and `seed_posts`. Those commands
reuse every user whose username starts with `seed_user_`, so the users
created here become the creators, members, authors and voters.

Usage:
    python manage.py seed_users                      # 200 users, unusable passwords
    python manage.py seed_users --count 500
    python manage.py seed_users --password devpass1  # every seed user can log in with this
    python manage.py seed_users --clear --seed 7     # wipe seeded users, reproducible rerun

Notes:
    * Login is by email: seed_user_N@example.com
    * Idempotent: users that already exist are skipped, and any seed user that
      is missing a profile or settings row gets one.
    * Rows are written with bulk_create(), which does not fire post_save
      signals, so this works even if you auto-create profiles/settings in a
      signal (it checks for existing rows and never creates duplicates).
    * `--clear` deletes the seed users; communities, memberships, posts and
      votes they own cascade-delete with them.
"""

import random
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import UserProfile, UserSettings  # <- adjust app name

User = get_user_model()

SEED_USER_PREFIX = "seed_user_"
EMAIL_DOMAIN = "example.com"

# Edit these pools freely.
FIRST_NAMES = [
    "Abel",
    "Selam",
    "Dawit",
    "Hanna",
    "Yonas",
    "Meron",
    "Samuel",
    "Liya",
    "Nahom",
    "Betty",
    "Kaleb",
    "Tigist",
    "Biruk",
    "Eden",
    "Henok",
    "Ruth",
    "Amanuel",
    "Bethel",
    "Ephrem",
    "Mihret",
    "Fikru",
    "Sara",
    "Tsegaye",
    "Rahel",
    "Daniel",
    "Emma",
    "Michael",
    "Sophia",
    "James",
    "Olivia",
    "David",
    "Amina",
    "Omar",
    "Fatima",
    "Ahmed",
    "Zainab",
    "Ibrahim",
    "Maryam",
    "John",
    "Grace",
    "Peter",
    "Mercy",
    "Kofi",
    "Ama",
    "Chen",
    "Mei",
    "Raj",
    "Priya",
    "Carlos",
    "Lucia",
]
LAST_NAMES = [
    "Tesfaye",
    "Bekele",
    "Alemu",
    "Girma",
    "Haile",
    "Tadesse",
    "Mengistu",
    "Abebe",
    "Kebede",
    "Desta",
    "Wolde",
    "Assefa",
    "Getachew",
    "Mulugeta",
    "Negash",
    "Yilma",
    "Smith",
    "Johnson",
    "Brown",
    "Williams",
    "Hassan",
    "Ali",
    "Mohammed",
    "Khan",
    "Okafor",
    "Mensah",
    "Nkosi",
    "Wang",
    "Li",
    "Patel",
    "Garcia",
    "Martinez",
]
UNIVERSITIES = [
    "Addis Ababa University",
    "Adama Science and Technology University",
    "Bahir Dar University",
    "Jimma University",
    "Haramaya University",
    "Hawassa University",
    "University of Gondar",
    "Mekelle University",
    "Ambo University",
    "Debre Berhan University",
]
BIOS = [
    "Student, coffee enthusiast and aspiring builder of useful things.",
    "Always up for a good study session or a late-night project.",
    "Here to learn, meet people and join clubs that match my interests.",
    "Curious about everything. Currently juggling classes and side projects.",
    "Big fan of weekend hikes, good books and campus events.",
    "Trying to make the most of university life, one club at a time.",
    "",  # some users leave the bio empty
    "",
]
LANGUAGES = ["en", "en", "en", "en", "am", "om", "fr", "ar"]


class Command(BaseCommand):
    help = "Seed users together with their profiles and settings."

    def add_arguments(self, parser):
        parser.add_argument(
            "--count", type=int, default=200, help="Number of seed users (default 200)"
        )
        parser.add_argument(
            "--password",
            type=str,
            default=None,
            help="Password for all seed users. Omit for unusable passwords.",
        )
        parser.add_argument(
            "--days",
            type=int,
            default=180,
            help="Spread created_at over this many past days (default 180)",
        )
        parser.add_argument(
            "--clear", action="store_true", help="Delete previously seeded users first"
        )
        parser.add_argument(
            "--seed", type=int, default=None, help="Random seed for reproducible output"
        )

    @transaction.atomic
    def handle(self, *args, **opts):
        if opts["seed"] is not None:
            random.seed(opts["seed"])

        if opts["clear"]:
            deleted, _ = User.objects.filter(
                username__startswith=SEED_USER_PREFIX
            ).delete()
            self.stdout.write(self.style.WARNING(f"Cleared {deleted} seeded objects."))

        users_created = self._create_users(
            opts["count"], opts["password"], opts["days"]
        )
        profiles_created = self._create_profiles()
        settings_created = self._create_settings()

        self.stdout.write(
            self.style.SUCCESS(
                f"Done: {users_created} users, {profiles_created} profiles, "
                f"{settings_created} settings created."
            )
        )
        if opts["password"]:
            self.stdout.write(
                f"Log in with e.g. seed_user_1@{EMAIL_DOMAIN} / {opts['password']}"
            )

    # ------------------------------------------------------------------ users

    def _create_users(self, count, password, days):
        # Hash once and reuse: PBKDF2 per user would take minutes for hundreds of users.
        # make_password(None) yields an unusable password.
        password_hash = make_password(password)

        wanted = [
            (f"{SEED_USER_PREFIX}{i}", f"{SEED_USER_PREFIX}{i}@{EMAIL_DOMAIN}")
            for i in range(1, count + 1)
        ]
        existing_usernames = set(
            User.objects.filter(username__in=[u for u, _ in wanted]).values_list(
                "username", flat=True
            )
        )
        existing_emails = set(
            User.objects.filter(email__in=[e for _, e in wanted]).values_list(
                "email", flat=True
            )
        )

        now = timezone.now()
        new_users = []
        for username, email in wanted:
            if username in existing_usernames or email in existing_emails:
                continue
            user = User(
                username=username,
                email=email,
                password=password_hash,
                is_verified=random.random() < 0.9,
                is_staff=False,
                is_active=random.random() < 0.97,
            )
            user._seed_created_at = now - timedelta(days=random.uniform(1, days))
            new_users.append(user)

        User.objects.bulk_create(new_users, batch_size=500)

        # auto_now_add stamps "now" on insert, so backdate afterwards.
        for user in new_users:
            user.created_at = user._seed_created_at
        User.objects.bulk_update(new_users, ["created_at"], batch_size=500)
        return len(new_users)

    # ------------------------------------------------------------------ profiles

    def _create_profiles(self):
        users = list(
            User.objects.filter(
                username__startswith=SEED_USER_PREFIX, profile__isnull=True
            )
        )
        profiles = []
        for user in users:
            profiles.append(
                UserProfile(
                    user=user,
                    first_name=random.choice(FIRST_NAMES),
                    last_name=random.choice(LAST_NAMES),
                    bio=random.choice(BIOS),
                    university=random.choice(UNIVERSITIES),
                )
            )
        UserProfile.objects.bulk_create(profiles, batch_size=500)

        # keep profile timestamps consistent with the account's
        for profile, user in zip(profiles, users):
            profile.created_at = user.created_at
        UserProfile.objects.bulk_update(profiles, ["created_at"], batch_size=500)
        return len(profiles)

    # ------------------------------------------------------------------ settings

    def _create_settings(self):
        users = list(
            User.objects.filter(
                username__startswith=SEED_USER_PREFIX, settings__isnull=True
            )
        )
        themes = [choice for choice, _ in UserSettings.Theme.choices]
        settings = [
            UserSettings(
                user=user,
                email_notifications=random.random() < 0.8,
                push_notifications=random.random() < 0.7,
                theme=random.choice(themes),
                language=random.choice(LANGUAGES),
            )
            for user in users
        ]
        UserSettings.objects.bulk_create(settings, batch_size=500)
        return len(settings)
