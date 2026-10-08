from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import models

from apps.posts.models import Post

User = get_user_model()


class Comment(models.Model):
    author = models.ForeignKey(User, on_delete=models.DO_NOTHING)
    post = models.ForeignKey(Post, on_delete=models.CASCADE)
    content = models.TextField()
    upvote = models.ManyToManyField(User, related_name="c_upvoters")
    downvote = models.ManyToManyField(User, related_name="c_downvoters")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.content

    def save(self, *args, **kwargs):
        if not self.content or not self.content.strip():
            raise ValidationError("Comment content cannot be empty.")

        self.content = self.content.strip()
        super().save(*args, **kwargs)

    @property
    def excerpt(self):
        return (
            self.content[:120] + ("..." if len(self.content) > 120 else "")
            if self.content
            else ""
        )

    @property
    def score(self):
        return self.upvote.count() - self.downvote.count()
