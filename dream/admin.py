from django.contrib import admin
from django.db.models import Count, Q

from .models import Dream, MonobankJar, SavedDream


@admin.register(Dream)
class DreamAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "title",
        "user",
        "view_count",
        "guest_count",
        "budget",
        "recipient_category",
        "fulfillment_method",
        "status",
        "created_at",
        "deleted_at",
    )

    list_filter = (
        "status",
        "recipient_category",
        "fulfillment_method",
        "created_at",
        ("deleted_at", admin.EmptyFieldListFilter),
    )

    search_fields = (
        "title",
        "description",
        "user__email",
        "user__full_name",
    )

    readonly_fields = (
        "status",
        "created_at",
        "updated_at",
        "published_at",
        "reserved_until",
        "fulfilled_at",
        "deleted_at",
    )

    autocomplete_fields = ("user",)

    list_select_related = ("user",)

    ordering = ("-created_at",)

    list_per_page = 25

    fieldsets = (
        (
            "Основна інформація",
            {
                "fields": (
                    "user",
                    "title",
                    "description",
                    "budget",
                    "image",
                ),
            },
        ),
        (
            "Отримувач",
            {
                "fields": (
                    "recipient_category",
                    "age",
                ),
            },
        ),
        (
            "Спосіб здійснення мрії",
            {
                "fields": (
                    "fulfillment_method",
                    "product_url",
                    "monobank_url",
                ),
            },
        ),
        (
            "Статус",
            {
                "fields": ("status",),
            },
        ),
        (
            "Додаткова інформація",
            {
                "fields": (
                    "created_at",
                    "updated_at",
                    "published_at",
                    "reserved_until",
                    "fulfilled_at",
                    "deleted_at",
                ),
                "classes": ("collapse",),
            },
        ),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            total_views=Count("daily_views"),
            guest_views=Count(
                "daily_views", filter=Q(daily_views__is_guest=True)
            ),
        )

    @admin.display(description="Перегляди", ordering="total_views")
    def view_count(self, obj):
        return obj.total_views

    @admin.display(description="З них гостьові", ordering="guest_views")
    def guest_count(self, obj):
        return obj.guest_views

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        if obj is not None and obj.status != Dream.Status.DRAFT:
            return False

        return super().has_change_permission(request, obj)


@admin.register(SavedDream)
class SavedDreamAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "dream",
        "created_at",
    )

    search_fields = (
        "user__email",
        "dream__title",
    )

    list_filter = ("created_at",)

    list_select_related = ("user", "dream")

    autocomplete_fields = ("user", "dream")

    readonly_fields = ("created_at",)

    ordering = ("-created_at",)


@admin.register(MonobankJar)
class MonobankJarAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "dream",
        "current_balance",
        "total_collected",
        "goal",
        "display_progress",
        "last_synced_at",
    )

    search_fields = (
        "dream__title",
        "dream__user__email",
        "jar_id",
    )

    list_select_related = ("dream",)

    ordering = ("-created_at",)

    readonly_fields = (
        "dream",
        "jar_id",
        "current_balance",
        "total_collected",
        "goal",
        "display_progress",
        "last_synced_at",
        "created_at",
        "updated_at",
    )

    @admin.display(description="Прогрес збору")
    def display_progress(self, obj):
        return f"{obj.progress_percentage}%"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
