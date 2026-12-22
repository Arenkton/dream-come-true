from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from users.models import Profile, User


class ProfileInline(admin.StackedInline):
    model = Profile
    extra = 0
    max_num = 1
    can_delete = False
    verbose_name = "User profile"
    verbose_name_plural = "User profile"

    readonly_fields = (
        "profile_completed",
        "can_submit_wish",
        "created_at",
        "updated_at",
        "nova_post_branch_id",
        "nova_post_branch_name",
    )

    fieldsets = (
        ("Personal information", {
            "fields": (
                "avatar",
                ("first_name", "last_name"),
                ("phone", "birth_date"),
                "recipient_category",
                "bio",
            ),
        }),
        ("Delivery information", {
            "fields": (
                "region",
                "city",
                "nova_post_branch_id",
                "nova_post_branch_name",
            ),
        }),
        ("Profile status", {
            "fields": (
                "profile_completed",
                "can_submit_wish",
            ),
        }),
        ("Profile timestamps", {
            "fields": (
                "created_at",
                "updated_at",
            ),
            "classes": ("collapse",),
        }),
    )

    @admin.display(boolean=True, description="Profile completed")
    def profile_completed(self, obj):
        return obj.is_complete

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    inlines = (ProfileInline,)

    list_display = (
        "id",
        "email",
        "full_name",
        "is_active",
        "is_email_verified",
        "profile_completed",
        "is_staff",
        "date_joined",
    )

    list_filter = (
        "is_active",
        "is_email_verified",
        "is_staff",
        "is_superuser",
        "profile__recipient_category",
        "profile__region",
    )

    search_fields = (
        "email",
        "full_name",
        "profile__first_name",
        "profile__last_name",
        "profile__phone",
        "profile__city",
    )

    ordering = ("-date_joined",)
    list_select_related = ("profile",)

    readonly_fields = (
        "date_joined",
        "last_login",
        "google_sub",
    )

    fieldsets = (
        ("Account information", {
            "fields": (
                "email",
                "password",
                "full_name",
                "google_sub",
            ),
        }),
        ("Account status", {
            "fields": (
                "is_active",
                "is_email_verified",
            ),
        }),
        ("Permissions", {
            "fields": (
                "is_staff",
                "is_superuser",
                "groups",
                "user_permissions",
            ),
            "classes": ("collapse",),
        }),
        ("Important dates", {
            "fields": (
                "last_login",
                "date_joined",
            ),
            "classes": ("collapse",),
        }),
    )

    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": (
                "email",
                "full_name",
                "password1",
                "password2",
                "is_active",
                "is_email_verified",
            ),
        }),
    )

    @admin.display(boolean=True, description="Profile completed")
    def profile_completed(self, obj):
        profile = getattr(obj, "profile", None)
        return profile.is_complete if profile else None
