from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse
from rest_framework.exceptions import APIException

from dream.forms import CancellationReviewForm
from dream.services.cancellation import review_cancellation_request

from django.contrib import admin
from django.db.models import Count, Q

from .models import (
    Dream,
    MonobankJar,
    Reservation,
    SavedDream,
    ReservationCancellationRequest,
)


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


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "dream",
        "user",
        "email",
        "status",
        "created_at",
    )

    list_filter = (
        "status",
        "created_at",
    )

    search_fields = (
        "dream__title",
        "email",
        "user__email",
    )

    list_select_related = (
        "dream",
        "user",
    )

    ordering = ("-created_at",)

    list_per_page = 25

    readonly_fields = (
        "dream",
        "user",
        "email",
        "status",
        "created_at",
        "updated_at",
        "completed_at",
        "cancelled_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ReservationCancellationRequest)
class ReservationCancellationRequestAdmin(admin.ModelAdmin):
    form = CancellationReviewForm

    list_display = (
        "id",
        "dream_title",
        "requested_by",
        "status",
        "created_at",
        "reviewed_by",
        "reviewed_at",
    )

    list_filter = (
        "status",
        "created_at",
        "reviewed_at",
    )

    search_fields = (
        "reservation__dream__title",
        "requested_by__email",
        "reservation__email",
        "reason",
    )

    list_select_related = (
        "reservation",
        "reservation__dream",
        "requested_by",
        "reviewed_by",
    )

    ordering = ("-created_at",)

    list_per_page = 25

    readonly_fields = (
        "reservation",
        "requested_by",
        "reason",
        "status",
        "created_at",
        "reviewed_by",
        "reviewed_at",
    )

    @admin.display(description="Мрія")
    def dream_title(self, obj):
        return obj.reservation.dream.title

    def get_fields(self, request, obj=None):
        fields = [
            "reservation",
            "requested_by",
            "reason",
            "status",
            "created_at",
        ]

        if obj and obj.status == obj.Status.PENDING:
            fields.append("decision")

        fields.extend(
            [
                "admin_comment",
                "reviewed_by",
                "reviewed_at",
            ]
        )

        return fields

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))

        if obj and obj.status != obj.Status.PENDING:
            fields.append("admin_comment")

        return fields

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        if obj and obj.status != obj.Status.PENDING:
            return False

        return super().has_change_permission(request, obj)

    def save_model(self, request, obj, form, change):
        reviewed_request = review_cancellation_request(
            request_id=obj.pk,
            admin_user=request.user,
            decision=form.cleaned_data["decision"],
            comment=form.cleaned_data.get("admin_comment", ""),
        )

        obj.status = reviewed_request.status
        obj.admin_comment = reviewed_request.admin_comment
        obj.reviewed_by = reviewed_request.reviewed_by
        obj.reviewed_at = reviewed_request.reviewed_at

    def changeform_view(
        self,
        request,
        object_id=None,
        form_url="",
        extra_context=None,
    ):
        try:
            return super().changeform_view(
                request,
                object_id,
                form_url,
                extra_context,
            )
        except APIException as exc:
            self.message_user(
                request,
                str(exc.detail),
                level=messages.ERROR,
            )

            return redirect(
                reverse(
                    "admin:dream_reservationcancellationrequest_changelist"
                )
            )
