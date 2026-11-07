import colorsys
import random

from django.contrib.auth import get_user_model
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.utils.text import slugify

User = get_user_model()


def generate_colorful_hex():
    hue = random.random()
    saturation = random.uniform(0.7, 1.0)
    lightness = random.uniform(0.45, 0.65)
    r, g, b = colorsys.hls_to_rgb(hue, lightness, saturation)
    return f"#{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}"


def unique_slugify(instance, value, fallback="item", max_length=255):
    """Return a slug for `value` that is unique among instance's model."""
    # leave room for a "-123456" style suffix
    base = slugify(value)[: max_length - 8] or fallback
    slug = base
    model = type(instance)
    n = 2
    while model.objects.filter(slug=slug).exclude(pk=instance.pk).exists():
        slug = f"{base}-{n}"
        n += 1
    return slug


class Category(models.Model):
    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255, unique=True, blank=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slugify(self, self.name, fallback="category")
        super().save(*args, **kwargs)


class Community(models.Model):
    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255, unique=True, blank=True)
    description = models.TextField()
    icon = models.ImageField(upload_to="communities/icon/", blank=True, null=True)
    banner = models.ImageField(upload_to="communities/banner/", blank=True, null=True)
    creator = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="created_communities",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_private = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    member_limit = models.PositiveIntegerField(null=True, blank=True)
    rules = ArrayField(models.CharField(max_length=255), blank=True, default=list)
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="communities",
    )
    color = models.CharField(max_length=7, default=generate_colorful_hex)  # hex code

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slugify(self, self.name, fallback="community")
        super().save(*args, **kwargs)

    @property
    def member_count(self):
        return self.members.filter(is_active=True).count()

    def is_member(self, user):
        if user is None or not user.is_authenticated:
            return False
        return self.members.filter(user=user, is_active=True).exists()

    def can_manage(self, user):
        if user is None or not user.is_authenticated:
            return False
        if self.creator_id == user.pk:
            return True
        return self.members.filter(
            user=user,
            is_active=True,
            role__in=["admin", "moderator"],
        ).exists()


class CommunityMember(models.Model):
    ROLE_CHOICES = [
        ("member", "Member"),
        ("moderator", "Moderator"),
        ("admin", "Admin"),
    ]

    community = models.ForeignKey(
        Community,
        on_delete=models.CASCADE,
        related_name="members",
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="community_memberships",
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default="member")
    joined_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["community", "user"], name="unique_community_member"
            )
        ]

    def __str__(self):
        return f"{self.user} -> {self.community}"
