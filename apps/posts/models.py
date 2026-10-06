from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.text import slugify

User = get_user_model()


class Post(models.Model):
    POST_TYPE_CHOICES = (
        ("file", "File"),
        ("image", "Image"),
        ("link", "Link"),
        ("question", "Question"),
        ("poll", "Poll"),
    )

    STATUS_CHOICES = (
        ("draft", "Draft"),
        ("published", "Published"),
        ("archived", "Archived"),
    )

    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name="posts")
    community = models.ForeignKey(
        "communities.Community",
        on_delete=models.CASCADE,
        related_name="posts",
    )
    title = models.CharField(max_length=200)
    content = models.TextField(blank=True, default="")
    post_type = models.CharField(
        max_length=20,
        choices=POST_TYPE_CHOICES,
        default="question",
    )
    image = models.ImageField(upload_to="posts/image/", blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="published",
    )
    slug = models.SlugField(blank=True, unique=True)
    upvote = models.ManyToManyField(User, related_name="upvoters")
    downvote = models.ManyToManyField(User, related_name="downvoters")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.title or not self.title.strip():
            raise ValidationError("Post title cannot be empty.")
        
        self.title = self.title.strip()
        self.content = self.content.strip() if self.content else ""

        if self.status not in dict(self.STATUS_CHOICES):
            raise ValidationError("Invalid post status.")

        if self.post_type not in dict(self.POST_TYPE_CHOICES):
            raise ValidationError("Invalid post type.")
        if not self.slug:
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)

    @property
    def excerpt(self):
        return (
            self.content[:120] + ("..." if len(self.content) > 120 else "")
            if self.content
            else ""
        )
