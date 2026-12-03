from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient, APIRequestFactory, APITestCase

from apps.communities.models import Category, Community, CommunityMember
from apps.communities.serializers import (
    CommunityDetailSerializer,
    CommunityMemberSerializer,
    CommunitySerializer,
)

User = get_user_model()


class CommunityModelTests(TestCase):
    def setUp(self):
        self.creator = User.objects.create_user(
            email="creator@example.com",
            username="creator",
            password="secret123",
        )
        self.member = User.objects.create_user(
            email="member@example.com",
            username="member",
            password="secret123",
        )

    def test_community_slug_is_generated_from_name(self):
        community = Community.objects.create(
            name="Campus Coding Club",
            description="A space for coding events and collaboration.",
            creator=self.creator,
        )

        self.assertEqual(community.slug, "campus-coding-club")

    def test_community_color_is_generated_as_a_hex_color(self):
        community = Community.objects.create(
            name="Colorful Club",
            description="A community with an automatically generated color.",
            creator=self.creator,
        )

        self.assertRegex(community.color, r"^#[0-9a-fA-F]{6}$")

    def test_community_color_can_be_set_when_slug_already_exists(self):
        community = Community.objects.create(
            name="Custom Color Club",
            slug="custom-color-club",
            description="A community with a selected color.",
            creator=self.creator,
            color="#A1B2C3",
        )

        self.assertEqual(community.color, "#A1B2C3")

    def test_category_slug_is_generated_from_name(self):
        category = Category.objects.create(name="Computer Science")

        self.assertEqual(category.slug, "computer-science")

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


class CommunitySerializerTests(TestCase):
    def setUp(self):
        self.creator = User.objects.create_user(
            email="creator@example.com",
            username="creator",
            password="secret123",
        )
        self.member = User.objects.create_user(
            email="member@example.com",
            username="member",
            password="secret123",
        )
        self.community = Community.objects.create(
            name="AI Club",
            description="Students exploring AI projects.",
            creator=self.creator,
        )
        CommunityMember.objects.create(
            community=self.community,
            user=self.creator,
            role="admin",
            is_active=True,
        )
        CommunityMember.objects.create(
            community=self.community,
            user=self.member,
            role="member",
            is_active=True,
        )

    def test_serializer_returns_nested_creator_and_membership_fields(self):
        request = APIRequestFactory().get("/")
        request.user = self.member

        serializer = CommunitySerializer(
            instance=self.community,
            context={"request": request},
        )

        data = serializer.data

        self.assertEqual(data["creator"]["id"], self.creator.id)
        self.assertEqual(data["creator"]["username"], "creator")
        self.assertEqual(data["member_count"], 2)
        self.assertTrue(data["is_member"])
        self.assertFalse(data["can_manage"])
        self.assertEqual(data["color"], self.community.color)
        self.assertEqual(data["category"], None)

        creator_request = APIRequestFactory().get("/")
        creator_request.user = self.creator
        creator_serializer = CommunitySerializer(
            instance=self.community,
            context={"request": creator_request},
        )
        creator_data = creator_serializer.data
        self.assertTrue(creator_data["can_manage"])

    def test_serializer_accepts_category_id_and_keeps_color_read_only(self):
        category = Category.objects.create(name="Technology")
        serializer = CommunitySerializer(
            data={
                "name": "Developer Circle",
                "description": "A community for developers.",
                "category_id": category.pk,
                "color": "#000000",
            }
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data["category"], category)
        self.assertNotIn("color", serializer.validated_data)

    def test_serializer_ignores_blank_rules(self):
        serializer = CommunitySerializer(
            data={
                "name": "Developer Circle",
                "description": "A community for developers.",
                "rules": [""],
            }
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data["rules"], [])

    def test_detail_serializer_returns_serialized_community_and_posts(self):
        request = APIRequestFactory().get("/")
        request.user = self.member

        self.community.posts.create(
            author=self.creator,
            title="First Post",
            content="Hello community!",
            post_type="question",
            status="published",
        )
        self.community.posts.create(
            author=self.member,
            title="Second Post",
            content="Another update",
            post_type="question",
            status="published",
        )

        serializer = CommunityDetailSerializer(
            self.community,
            context={"request": request},
        )

        data = serializer.data

        self.assertEqual(data["community"]["id"], self.community.id)
        self.assertEqual(len(data["posts"]), 2)
        self.assertEqual(
            [post["title"] for post in data["posts"]],
            ["Second Post", "First Post"],
        )
        self.assertEqual(data["posts"][0]["community"]["id"], self.community.id)

    def test_member_serializer_returns_membership_and_nested_user_fields(self):
        membership = CommunityMember.objects.get(
            community=self.community,
            user=self.member,
        )

        data = CommunityMemberSerializer(membership).data

        self.assertEqual(
            set(data),
            {"id", "user", "role", "joined_at", "is_active"},
        )
        self.assertEqual(data["id"], membership.id)
        self.assertEqual(data["role"], "member")
        self.assertTrue(data["is_active"])
        self.assertTrue(data["joined_at"])
        self.assertEqual(data["user"]["id"], self.member.id)
        self.assertEqual(data["user"]["username"], self.member.username)
        self.assertIn("avatar", data["user"]["profile"])
        self.assertNotIn("password", data["user"])

    def test_member_serializer_supports_multiple_memberships(self):
        CommunityMember.objects.filter(
            community=self.community,
            user=self.member,
        ).update(is_active=False)
        memberships = CommunityMember.objects.filter(community=self.community).order_by(
            "id"
        )

        data = CommunityMemberSerializer(memberships, many=True).data

        self.assertEqual(len(data), 2)
        self.assertEqual(
            [member["user"]["username"] for member in data],
            ["creator", "member"],
        )
        self.assertEqual([member["is_active"] for member in data], [True, False])


class CommunityViewSetTests(APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.creator = User.objects.create_user(
            email="creator@example.com",
            username="creator",
            password="secret123",
        )
        self.member = User.objects.create_user(
            email="member@example.com",
            username="member",
            password="secret123",
        )

    def test_create_community_sets_creator_and_admin_membership(self):
        self.client.force_authenticate(user=self.creator)
        url = reverse("communities-list")

        response = self.client.post(
            url,
            {
                "name": "Web Dev Circle",
                "description": "Frontend and backend builders.",
                "is_private": False,
                "member_limit": 50,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        community = Community.objects.get(name="Web Dev Circle")
        self.assertEqual(community.creator, self.creator)
        self.assertTrue(
            CommunityMember.objects.filter(
                community=community,
                user=self.creator,
                role="admin",
                is_active=True,
            ).exists()
        )

    def test_create_community_accepts_rules_and_category(self):
        category = Category.objects.create(name="Technology")
        self.client.force_authenticate(user=self.creator)

        with patch(
            "apps.communities.models.generate_colorful_hex",
            return_value="#123ABC",
        ):
            response = self.client.post(
                reverse("communities-list"),
                {
                    "name": "Campus Developers",
                    "description": "A place for campus developers.",
                    "rules": ["Be respectful", "No spam"],
                    "category_id": category.pk,
                    "color": "#000000",
                },
                format="json",
            )

        self.assertEqual(response.status_code, 201)
        community = Community.objects.get(name="Campus Developers")
        self.assertEqual(community.rules, ["Be respectful", "No spam"])
        self.assertEqual(community.category, category)
        self.assertEqual(response.data["rules"], ["Be respectful", "No spam"])
        self.assertEqual(response.data["category"]["id"], category.pk)

    def test_retrieve_community_returns_detail_serializer_payload(self):
        community = Community.objects.create(
            name="Design Society",
            description="Design students collaborating on projects.",
            creator=self.creator,
        )
        CommunityMember.objects.create(
            community=community,
            user=self.creator,
            role="admin",
            is_active=True,
        )
        first = community.posts.create(
            author=self.creator,
            title="First Post",
            content="Hello community!",
            post_type="question",
            status="published",
        )
        second = community.posts.create(
            author=self.member,
            title="Second Post",
            content="Another update",
            post_type="question",
            status="published",
        )

        self.client.force_authenticate(user=self.creator)
        url = reverse("communities-detail", args=[community.slug])
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["community"]["id"], community.id)
        self.assertEqual(response.data["community"]["slug"], community.slug)
        self.assertEqual(response.data["community"]["color"], community.color)
        self.assertEqual(len(response.data["posts"]), 2)
        self.assertEqual(
            [post["title"] for post in response.data["posts"]],
            [second.title, first.title],
        )

    def test_list_my_communities_returns_only_active_memberships(self):
        joined = Community.objects.create(
            name="Design Society",
            description="Design students collaborating on projects.",
            creator=self.creator,
        )
        CommunityMember.objects.create(
            community=joined,
            user=self.member,
            role="member",
            is_active=True,
        )
        not_joined = Community.objects.create(
            name="Robotics Club",
            description="Robotics enthusiasts and builders.",
            creator=self.creator,
        )
        inactive_membership = CommunityMember.objects.create(
            community=not_joined,
            user=self.member,
            role="member",
            is_active=True,
        )
        inactive_membership.is_active = False
        inactive_membership.save(update_fields=["is_active"])

        self.client.force_authenticate(user=self.member)
        response = self.client.get(
            reverse("communities-list"),
            {"my_communities": "true"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data], [joined.id])

    def test_list_my_communities_requires_authentication(self):
        response = self.client.get(
            reverse("communities-list"),
            {"my_communities": "true"},
        )

        self.assertIn(response.status_code, (401, 403))

    def test_category_endpoints_list_publicly_and_require_authentication_to_create(
        self,
    ):
        category = Category.objects.create(
            name="Technology",
            description="Technology clubs and projects.",
        )

        list_response = self.client.get(reverse("categories-list"))

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data[0]["id"], category.id)
        self.assertEqual(list_response.data[0]["slug"], "technology")

        create_url = reverse("categories-list")
        unauthenticated_response = self.client.post(
            create_url,
            {"name": "Arts", "description": "Creative campus communities."},
            format="json",
        )
        self.assertIn(unauthenticated_response.status_code, (401, 403))

        self.client.force_authenticate(user=self.creator)
        create_response = self.client.post(
            create_url,
            {"name": "Arts", "description": "Creative campus communities."},
            format="json",
        )

        self.assertEqual(create_response.status_code, 201)
        self.assertEqual(create_response.data["slug"], "arts")

    def test_join_action_adds_user_as_member(self):
        community = Community.objects.create(
            name="Design Society",
            description="Design students collaborating on projects.",
            creator=self.creator,
        )

        self.client.force_authenticate(user=self.member)
        url = reverse("communities-join", args=[community.slug])

        response = self.client.post(url)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            CommunityMember.objects.filter(
                community=community,
                user=self.member,
                role="member",
                is_active=True,
            ).exists()
        )
        self.assertEqual(response.data["status"], "joined")

    def test_leave_action_marks_membership_inactive(self):
        community = Community.objects.create(
            name="Robotics Club",
            description="Robotics enthusiasts and builders.",
            creator=self.creator,
        )
        membership = CommunityMember.objects.create(
            community=community,
            user=self.member,
            role="member",
            is_active=True,
        )

        self.client.force_authenticate(user=self.member)
        url = reverse("communities-leave", args=[community.slug])

        response = self.client.post(url)

        self.assertEqual(response.status_code, 200)
        membership.refresh_from_db()
        self.assertFalse(membership.is_active)
        self.assertEqual(response.data["status"], "left")

    @override_settings(
        CACHES={
            "default": {
                "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            }
        }
    )
    def test_join_and_leave_invalidate_cached_my_communities_list(self):
        community = Community.objects.create(
            name="Design Society",
            description="Design students collaborating on projects.",
            creator=self.creator,
        )
        self.client.force_authenticate(user=self.member)
        list_url = reverse("communities-list")
        list_params = {"my_communities": "true"}

        initial_response = self.client.get(list_url, list_params)
        self.assertEqual(initial_response.data, [])

        with self.captureOnCommitCallbacks(execute=True):
            join_response = self.client.post(
                reverse("communities-join", args=[community.slug])
            )

        self.assertEqual(join_response.status_code, 200)
        joined_response = self.client.get(list_url, list_params)
        self.assertEqual(
            [item["id"] for item in joined_response.data],
            [community.id],
        )

        with self.captureOnCommitCallbacks(execute=True):
            leave_response = self.client.post(
                reverse("communities-leave", args=[community.slug])
            )

        self.assertEqual(leave_response.status_code, 200)
        left_response = self.client.get(list_url, list_params)
        self.assertEqual(left_response.data, [])
