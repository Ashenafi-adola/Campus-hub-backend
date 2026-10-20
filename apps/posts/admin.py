from django.contrib import admin

from .models import Post, PollOption, PollVote, SavedPost


@admin.register(PollOption)
class PollOptionAdmin(admin.ModelAdmin):
    list_display = ("post", "text")
    search_fields = ("text", "post__title", "post__author__username")


@admin.register(PollVote)
class PollVoteAdmin(admin.ModelAdmin):
    list_display = ("option", "user")
    search_fields = ("option__text", "user__username", "user__email")


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "author",
        "community",
        "post_type",
        "image1",
        "image2",
        "image3",
        "image4",
        "created_at",
        "updated_at",
        "status",
    )
    list_filter = ("community", "post_type", "created_at", "status")
    search_fields = ("title", "content", "author__username", "author__email")
    readonly_fields = ("created_at", "updated_at")


@admin.register(SavedPost)
class PostAdmin(admin.ModelAdmin):
    list_display = ("user__username", "post__title")
    search_fields = ("post__title", "post__content", "user__username", "user__email")
    readonly_fields = ("created_at",)
