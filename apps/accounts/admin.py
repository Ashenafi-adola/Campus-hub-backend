from django.contrib import admin

from .models import User, UserProfile, UserSettings


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = (
        "email",
        "username",
        "is_verified",
        "is_staff",
        "is_active",
        "created_at",
    )
    list_filter = ("is_verified", "is_staff", "is_active")
    search_fields = ("email", "username")
    readonly_fields = ("created_at", "updated_at")
    fieldsets = (
        (
            "Account",
            {"fields": ("email", "username", "password")},
        ),
        (
            "Permissions",
            {
                "fields": (
                    "is_verified",
                    "is_staff",
                    "is_active",
                    "is_superuser",
                )
            },
        ),
        (
            "Dates",
            {"fields": ("created_at", "updated_at")},
        ),
    )
    actions = ["activate_users", "deactivate_users", "verify_users"]

    def activate_users(self, request, queryset):
        queryset.update(is_active=True)

    activate_users.short_description = "Activate selected users"

    def deactivate_users(self, request, queryset):
        queryset.update(is_active=False)

    deactivate_users.short_description = "Deactivate selected users"

    def verify_users(self, request, queryset):
        queryset.update(is_verified=True)

    verify_users.short_description = "Mark selected users as verified"


@admin.register(UserSettings)
class UserSettingsAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "email_notifications",
        "push_notifications",
        "theme",
        "language",
    )
    list_filter = ("email_notifications", "push_notifications", "theme", "language")
    search_fields = ("user__email", "user__username")


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "first_name", "last_name", "university")
    search_fields = ("user__email", "user__username", "first_name", "last_name")
    readonly_fields = ("created_at", "updated_at")
