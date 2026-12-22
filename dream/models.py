from decimal import Decimal

from django.conf import settings
from django.core.validators import (
    FileExtensionValidator,
    MinValueValidator,
)
from django.db import models

from users.models import Profile
from users.validators import validate_image_size


class Dream(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Чернетка"
        PUBLISHED = "published", "Опубліковано"
        RESERVED = "reserved", "Зарезервовано"
        FULFILLED = "fulfilled", "Здійснено"

    class FulfillmentMethod(models.TextChoices):
        DELIVERY = "delivery", "Доставка"
        MONOBANK = "monobank", "Банка mono"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="dreams",
    )

    title = models.CharField(
        max_length=150,
        blank=True,
    )
    description = models.TextField(
        max_length=3000,
        blank=True,
    )
    budget = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    image = models.ImageField(
        upload_to="dreams/",
        blank=True,
        validators=[
            FileExtensionValidator(
                allowed_extensions=["jpg", "jpeg", "png"]
            ),
            validate_image_size,
        ],
    )

    recipient_category = models.CharField(
        max_length=20,
        choices=Profile.RecipientCategory.choices,
        blank=True,
    )
    age = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
    )

    fulfillment_method = models.CharField(
        max_length=20,
        choices=FulfillmentMethod.choices,
        blank=True,
    )
    product_url = models.URLField(
        max_length=2048,
        blank=True,
    )
    monobank_url = models.URLField(
        max_length=2048,
        blank=True,
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    published_at = models.DateTimeField(
        null=True,
        blank=True,
    )
    reserved_until = models.DateTimeField(
        null=True,
        blank=True,
    )
    fulfilled_at = models.DateTimeField(
        null=True,
        blank=True,
    )
    deleted_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["user", "published_at"]),
            models.Index(fields=["status", "-published_at"]),
        ]

    def __str__(self):
        return self.title or f"Чернетка #{self.pk}"


class SavedDream(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="saved_dreams",
    )
    dream = models.ForeignKey(
        Dream,
        on_delete=models.CASCADE,
        related_name="saved_by",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "dream"],
                name="unique_saved_dream",
            ),
        ]

    def __str__(self):
        return f"{self.user.email} — {self.dream.title}"
