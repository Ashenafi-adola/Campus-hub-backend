from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.posts.models import Post

User = get_user_model()


class Comment(models.Model):
    author = models.ForeignKey(User, on_delete=models.CASCADE)
    parent = models.ForeignKey(
        "self", on_delete=models.CASCADE, blank=True, null=True, related_name="replies"
    )
    post = models.ForeignKey(Post, on_delete=models.CASCADE)
    content = models.TextField()
    upvote = models.ManyToManyField(User, related_name="c_upvoters", blank=True)
    downvote = models.ManyToManyField(User, related_name="c_downvoters", blank=True)
    accepted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # At most one accepted comment per post (race-safe)
            models.UniqueConstraint(
                fields=["post"],
                condition=Q(accepted=True),
                name="unique_accepted_comment_per_post",
            ),
            # Only top-level comments can be accepted
            # (on Django < 5.1 use `check=` instead of `condition=`)
            models.CheckConstraint(
                condition=Q(accepted=False) | Q(parent__isnull=True),
                name="only_top_level_comment_can_be_accepted",
            ),
        ]

    def __str__(self):
        return self.content

    def clean(self):
        if self.content is not None:
            self.content = self.content.strip()

        if not self.content:
            raise ValidationError("Comment content cannot be empty.")

        if self.parent_id is not None and self.parent.post_id != self.post_id:
            raise ValidationError("A reply must belong to the same post as its parent.")

        if self.accepted and self.parent_id is not None:
            raise ValidationError("Only top-level comments can be accepted.")

        if (
            self.accepted
            and Comment.objects.filter(post_id=self.post_id, accepted=True)
            .exclude(pk=self.pk)
            .exists()
        ):
            raise ValidationError("Only one comment per post can be accepted.")

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    @property
    def excerpt(self):
        if not self.content:
            return ""
        return self.content[:120] + ("..." if len(self.content) > 120 else "")

    @property
    def is_parent(self):
        # True for top-level comments (consider renaming to `is_top_level`)
        return self.parent_id is None

    @property
    def score(self):
        return self.upvote.count() - self.downvote.count()
