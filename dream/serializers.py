from django.db import transaction

from copy import copy

from urllib.parse import urlparse

from rest_framework import serializers

from dream.services.publication import validate_dream_for_publication
from dream.models import (
    Dream,
    MonobankJar,
    Reservation,
    ReservationCancellationRequest,
)


class DreamWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Dream
        fields = (
            "id",
            "title",
            "description",
            "budget",
            "image",
            "recipient_category",
            "age",
            "fulfillment_method",
            "product_url",
            "monobank_url",
            "status",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "status",
            "created_at",
            "updated_at",
        )
        extra_kwargs = {
            "image": {
                "required": False,
                "allow_null": True,
            },
        }

    def validate_title(self, value):
        value = value.strip()

        if value and len(value) < 3:
            raise serializers.ValidationError(
                "Назва мрії повинна містити щонайменше 3 символи."
            )

        return value

    def validate_age(self, value):
        if value is not None and not 1 <= value <= 120:
            raise serializers.ValidationError(
                "Вік повинен бути від 1 до 120 років."
            )

        return value

    def validate_monobank_url(self, value):
        if not value:
            return value

        parsed_url = urlparse(value)

        if (
            parsed_url.scheme != "https"
            or parsed_url.hostname != "send.monobank.ua"
            or not parsed_url.path.startswith("/jar/")
            or not parsed_url.path.removeprefix("/jar/").strip("/")
        ):
            raise serializers.ValidationError(
                "Вкажіть коректне посилання на банку monobank."
            )

        return value

    def validate(self, attrs):
        instance = self.instance

        if instance and hasattr(instance, "monobank_jar"):
            protected_fields = (
                "monobank_url",
                "fulfillment_method",
                "budget",
            )

            errors = {}

            for field in protected_fields:
                if (
                    field in attrs
                    and attrs[field] != getattr(instance, field)
                ):
                    errors[field] = (
                        "Це поле не можна змінювати "
                        "після підключення банки."
                    )

            if errors:
                raise serializers.ValidationError(errors)

        if (
            instance
            and instance.status == Dream.Status.PUBLISHED
            and not hasattr(instance, "monobank_jar")
            and attrs.get("fulfillment_method")
            == Dream.FulfillmentMethod.MONOBANK
        ):
            raise serializers.ValidationError(
                {
                    "fulfillment_method": (
                        "Підключення банки доступне "
                        "під час публікації чернетки."
                    )
                }
            )

        fulfillment_method = attrs.get(
            "fulfillment_method",
            getattr(instance, "fulfillment_method", ""),
        )
        product_url = attrs.get(
            "product_url",
            getattr(instance, "product_url", ""),
        )
        monobank_url = attrs.get(
            "monobank_url",
            getattr(instance, "monobank_url", ""),
        )

        if product_url and monobank_url:
            raise serializers.ValidationError(
                "Оберіть лише один спосіб здійснення мрії."
            )

        if (
            fulfillment_method == Dream.FulfillmentMethod.DELIVERY
            and monobank_url
        ):
            raise serializers.ValidationError(
                {
                    "monobank_url": (
                        "Для доставки не можна вказувати "
                        "посилання на банку."
                    )
                }
            )

        if (
            fulfillment_method == Dream.FulfillmentMethod.MONOBANK
            and product_url
        ):
            raise serializers.ValidationError(
                {
                    "product_url": (
                        "Для збору коштів не можна вказувати "
                        "посилання на товар."
                    )
                }
            )

        if instance and instance.status == Dream.Status.PUBLISHED:
            updated_dream = copy(instance)

            for field, value in attrs.items():
                setattr(updated_dream, field, value)

            validate_dream_for_publication(updated_dream)

        return attrs

    def update(self, instance, validated_data):
        old_image = instance.image
        image_changed = "image" in validated_data

        instance = super().update(instance, validated_data)

        if (
            image_changed
            and old_image
            and old_image.name != instance.image.name
        ):
            storage = old_image.storage
            old_name = old_image.name

            transaction.on_commit(
                lambda: storage.delete(old_name),
                robust=True,
            )

        return instance


class MonobankJarSerializer(serializers.ModelSerializer):
    progress_percentage = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        read_only=True,
    )
    remaining_amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        read_only=True,
    )
    is_completed = serializers.BooleanField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)

    class Meta:
        model = MonobankJar
        fields = (
            "total_collected",
            "goal",
            "remaining_amount",
            "progress_percentage",
            "is_completed",
            "is_closed",
            "is_active",
            "completed_at",
            "last_synced_at",
        )
        read_only_fields = fields


class DreamListSerializer(serializers.ModelSerializer):
    recipient_name = serializers.CharField(
        source="user.profile.first_name",
        read_only=True,
        default="",
    )
    is_saved = serializers.BooleanField(
        read_only=True,
        default=False,
    )

    fundraising = MonobankJarSerializer(
        source="monobank_jar",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = Dream
        fields = (
            "id",
            "title",
            "description",
            "budget",
            "image",
            "recipient_name",
            "recipient_category",
            "age",
            "fulfillment_method",
            "status",
            "is_saved",
            "fundraising",
        )
        read_only_fields = fields


class DreamDetailSerializer(DreamListSerializer):
    class Meta(DreamListSerializer.Meta):
        fields = DreamListSerializer.Meta.fields + (
            "product_url",
            "monobank_url",
            "published_at",
        )
        read_only_fields = fields


class MyDreamSerializer(serializers.ModelSerializer):
    fundraising = MonobankJarSerializer(
        source="monobank_jar",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = Dream
        fields = (
            "id",
            "title",
            "budget",
            "image",
            "status",
            "fulfillment_method",
            "fundraising",
            "created_at",
            "updated_at",
            "published_at",
            "fulfilled_at",
        )
        read_only_fields = fields


class DreamPublishSerializer(serializers.Serializer):
    pass


class ReservationSerializer(serializers.ModelSerializer):
    dream_id = serializers.IntegerField(read_only=True)

    dream_title = serializers.CharField(
        source="dream.title",
        read_only=True,
    )
    dream_image = serializers.ImageField(
        source="dream.image",
        read_only=True,
    )
    dream_budget = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        source="dream.budget",
        read_only=True,
    )
    product_url = serializers.URLField(
        source="dream.product_url",
        read_only=True,
    )

    class Meta:
        model = Reservation
        fields = (
            "id",
            "dream_id",
            "dream_title",
            "dream_image",
            "dream_budget",
            "product_url",
            "status",
            "created_at",
            "completed_at",
            "cancelled_at",
        )
        read_only_fields = fields


class ReservationDeliverySerializer(serializers.ModelSerializer):
    first_name = serializers.CharField(
        source="dream.user.profile.first_name",
        read_only=True,
    )
    last_name = serializers.CharField(
        source="dream.user.profile.last_name",
        read_only=True,
    )
    phone = serializers.CharField(
        source="dream.user.profile.phone",
        read_only=True,
    )
    nova_post_branch_id = serializers.IntegerField(
        source="dream.user.profile.nova_post_branch_id",
        read_only=True,
    )
    nova_post_branch_name = serializers.CharField(
        source="dream.user.profile.nova_post_branch_name",
        read_only=True,
    )

    class Meta:
        model = Reservation
        fields = (
            "first_name",
            "last_name",
            "phone",
            "nova_post_branch_id",
            "nova_post_branch_name",
        )
        read_only_fields = fields


class CancellationRequestCreateSerializer(serializers.Serializer):
    reason = serializers.CharField(
        min_length=10,
        max_length=2000,
        trim_whitespace=True,
        error_messages={
            "required": "Вкажіть причину звернення.",
            "blank": "Причина звернення не може бути порожньою.",
            "min_length": (
                "Причина звернення повинна містити "
                "щонайменше 10 символів."
            ),
            "max_length": (
                "Причина звернення не може перевищувати "
                "2000 символів."
            ),
        },
    )


class CancellationRequestSerializer(serializers.ModelSerializer):
    dream_id = serializers.IntegerField(
        source="reservation.dream_id",
        read_only=True,
    )
    dream_title = serializers.CharField(
        source="reservation.dream.title",
        read_only=True,
    )

    class Meta:
        model = ReservationCancellationRequest
        fields = (
            "id",
            "dream_id",
            "dream_title",
            "reason",
            "status",
            "admin_comment",
            "created_at",
            "reviewed_at",
        )
        read_only_fields = fields
