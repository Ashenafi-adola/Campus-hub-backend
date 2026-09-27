from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase

from apps.communities.models import Community, CommunityMember

User = get_user_model()


class CommunityModelTests(TestCase):
    def setUp(self):
        self.creator = User.objects.create_user(
            email="creator@example.com",
            username="creator",
            password="secret123",
            bio="Creator bio",
        )
        self.member = User.objects.create_user(
            email="member@example.com",
            username="member",
            password="secret123",
            bio="Member bio",
        )

    def test_community_slug_is_generated_from_name(self):
        community = Community.objects.create(
            name="Campus Coding Club",
            description="A space for coding events and collaboration.",
            creator=self.creator,
        )

        self.assertEqual(community.slug, "campus-coding-club")

    def test_member_count_and_access_checks(self):
        community = Community.objects.create(
            name="Robotics Society",
            description="Robotics enthusiasts on campus.",
            creator=self.creator,
        )

        CommunityMember.objects.create(
            community=community,
            user=self.creator,
            role="admin",
        )
        CommunityMember.objects.create(
            community=community,
            user=self.member,
            role="member",
        )

        self.assertEqual(community.member_count, 2)
        self.assertTrue(community.is_member(self.creator))
        self.assertTrue(community.is_member(self.member))
        self.assertTrue(community.can_manage(self.creator))
        self.assertFalse(community.can_manage(self.member))

    def test_duplicate_membership_is_not_allowed(self):
        community = Community.objects.create(
            name="Design Hub",
            description="For design students.",
            creator=self.creator,
        )

        CommunityMember.objects.create(
            community=community,
            user=self.member,
            role="member",
        )

        with self.assertRaises(IntegrityError):
            CommunityMember.objects.create(
                community=community,
                user=self.member,
                role="admin",
            )
