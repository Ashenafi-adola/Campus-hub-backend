from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ValidationError
from django.db import models

User = get_user_model()


class Post(models.Model):
    POST_TYPE_CHOICES = (
        ("discussion", "Discussion"),
        ("image", "Image"),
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
    # The following fields are for image posts. They are optional and can be null.
    image1 = models.ImageField(upload_to="posts/image/", blank=True, null=True)
    image2 = models.ImageField(upload_to="posts/image/", blank=True, null=True)
    image3 = models.ImageField(upload_to="posts/image/", blank=True, null=True)
    image4 = models.ImageField(upload_to="posts/image/", blank=True, null=True)

    # The following fields are for poll posts. They are optional and can be null.
    poll_length = models.DurationField(
        blank=True,
        null=True,
        help_text="Duration for which the poll is active. Only applicable for poll posts.",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="published",
    )
    upvote = models.ManyToManyField(User, related_name="upvoters")
    downvote = models.ManyToManyField(User, related_name="downvoters")
    tags = ArrayField(
        models.CharField(max_length=50), blank=True, null=True, default=list
    )
    answered = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    def clean(self):
        errors = {}
        self.title = (self.title or "").strip()
        self.content = (self.content or "").strip()
        title_max_length = self._meta.get_field("title").max_length

        if not self.title:
            errors["title"] = "Post title cannot be empty."
        if len(self.title) > title_max_length:
            errors["title"] = f"Post title cannot exceed {title_max_length} characters."

        if self.post_type not in dict(self.POST_TYPE_CHOICES):
            errors["post_type"] = "Invalid post type."
        elif self.post_type == "question" and not self.content:
            errors["content"] = "Question posts must have content."
        elif self.post_type == "image" and not any(
            (self.image1, self.image2, self.image3, self.image4)
        ):
            errors["image1"] = "Image posts must have at least one image."
        elif self.post_type == "poll" and (
            not isinstance(self.poll_length, timedelta)
            or self.poll_length <= timedelta(0)
        ):
            errors["poll_length"] = "Poll length must be greater than zero."

        if self.status not in dict(self.STATUS_CHOICES):
            errors["status"] = "Invalid post status."

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.clean()
        self.full_clean()
        super().save(*args, **kwargs)

    @property
    def excerpt(self):
        return (
            self.content[:360] + ("..." if len(self.content) > 360 else "")
            if self.content
            else ""
        )


class PollOption(models.Model):
    post = models.ForeignKey(
        Post, on_delete=models.CASCADE, related_name="poll_options"
    )
    text = models.CharField(max_length=255)

    def __str__(self):
        return self.text


class PollVote(models.Model):
    option = models.ForeignKey(
        PollOption, on_delete=models.CASCADE, related_name="option_votes"
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="poll_votes")
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["option", "user"], name="unique_poll_vote")
        ]


class SavedPost(models.Model):
    post = models.ForeignKey(
        Post,
        on_delete=models.CASCADE,
        related_name="saved_post",
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="saved_by",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.post.title}"

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "post"],
                name="unique_saved_post_per_user",
            )
        ]
