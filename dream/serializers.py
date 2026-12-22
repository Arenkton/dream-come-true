from urllib.parse import urlparse

from rest_framework import serializers

from .models import Dream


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

        return attrs


class DreamListSerializer(serializers.ModelSerializer):
    recipient_name = serializers.CharField(
        source="user.profile.first_name",
        read_only=True,
        default="",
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
    class Meta:
        model = Dream
        fields = (
            "id",
            "title",
            "budget",
            "image",
            "status",
            "fulfillment_method",
            "created_at",
            "updated_at",
            "published_at",
            "reserved_until",
            "fulfilled_at",
        )
        read_only_fields = fields


class DreamPublishSerializer(serializers.Serializer):
    pass
