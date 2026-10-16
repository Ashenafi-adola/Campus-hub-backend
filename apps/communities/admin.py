from django.contrib import admin

from .models import Category, Community, CommunityMember


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name", "description")
    readonly_fields = ("slug",)


@admin.register(Community)
class CommunityAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "creator",
        "is_active",
        "is_private",
        "is_featured",
        "member_count",
        "created_at",
    )
    list_filter = (
        "is_active",
        "is_private",
        "is_featured",
        "category",
        "created_at",
    )
    search_fields = (
        "name",
        "description",
        "creator__username",
        "creator__email",
        "category__name",
    )
    readonly_fields = ("slug", "created_at", "updated_at", "member_count")
    fieldsets = (
        (
            "Basic info",
            {
                "fields": (
                    "name",
                    "slug",
                    "description",
                    "creator",
                    "category",
                    "rules",
                    "color",
                )
            },
        ),
        (
            "Media",
            {"fields": ("icon", "banner")},
        ),
        (
            "Settings",
            {
                "fields": (
                    "is_private",
                    "is_active",
                    "is_featured",
                    "member_limit",
                )
            },
        ),
        (
            "Timestamps",
            {"fields": ("created_at", "updated_at")},
        ),
    )

    actions = ["activate_communities", "deactivate_communities"]

    @admin.display(description="Members")
    def member_count(self, obj):
        return obj.member_count

    def activate_communities(self, request, queryset):
        queryset.update(is_active=True)

    activate_communities.short_description = "Activate selected communities"

    def deactivate_communities(self, request, queryset):
        queryset.update(is_active=False)

    deactivate_communities.short_description = "Deactivate selected communities"


@admin.register(CommunityMember)
class CommunityMemberAdmin(admin.ModelAdmin):
    list_display = ("community", "user", "role", "is_active", "joined_at")
    list_filter = ("role", "is_active", "community")
    search_fields = ("community__name", "user__username", "user__email")
    readonly_fields = ("joined_at",)
