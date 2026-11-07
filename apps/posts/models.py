from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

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
    # image posts
    image1 = models.ImageField(upload_to="posts/image/", blank=True, null=True)
    image2 = models.ImageField(upload_to="posts/image/", blank=True, null=True)
    image3 = models.ImageField(upload_to="posts/image/", blank=True, null=True)
    image4 = models.ImageField(upload_to="posts/image/", blank=True, null=True)

    # poll posts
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
    upvote = models.ManyToManyField(User, related_name="upvoters", blank=True)
    downvote = models.ManyToManyField(User, related_name="downvoters", blank=True)
    tags = ArrayField(models.CharField(max_length=50), blank=True, default=list)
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
        elif len(self.title) > title_max_length:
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
        # full_clean() already calls clean(). Targeted saves such as
        # save(update_fields=["answered"]) skip full validation so that
        # unrelated updates can't be blocked by other fields.
        if not kwargs.get("update_fields"):
            self.full_clean()
        super().save(*args, **kwargs)

    @property
    def excerpt(self):
        if not self.content:
            return ""
        return self.content[:360] + ("..." if len(self.content) > 360 else "")

    @property
    def poll_ends_at(self):
        if self.post_type != "poll" or not self.poll_length or not self.created_at:
            return None
        return self.created_at + self.poll_length

    @property
    def is_poll_open(self):
        ends_at = self.poll_ends_at
        return ends_at is not None and timezone.now() < ends_at


class PollOption(models.Model):
    post = models.ForeignKey(
        Post, on_delete=models.CASCADE, related_name="poll_options"
    )
    text = models.CharField(max_length=255)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["post", "text"], name="unique_poll_option_text_per_post"
            )
        ]

    def __str__(self):
        return self.text


class PollVote(models.Model):
    # Denormalized from option.post so the database can enforce one vote per poll.
    post = models.ForeignKey(
        Post,
        on_delete=models.CASCADE,
        related_name="poll_votes",
        editable=False,
    )
    option = models.ForeignKey(
        PollOption, on_delete=models.CASCADE, related_name="option_votes"
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="poll_votes")
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["post", "user"], name="unique_poll_vote_per_post"
            )
        ]

    def save(self, *args, **kwargs):
        # always derive the post from the option so the two can never disagree
        self.post_id = self.option.post_id
        super().save(*args, **kwargs)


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
