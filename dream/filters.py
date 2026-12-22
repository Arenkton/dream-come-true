from decimal import Decimal

from rest_framework import serializers

from dream.models import Dream
from users.models import Profile


class DreamFilterSerializer(serializers.Serializer):
    search = serializers.CharField(
        required=False,
        max_length=150,
        allow_blank=True,
    )
    category = serializers.ChoiceField(
        choices=Profile.RecipientCategory.choices,
        required=False,
    )
    fulfillment_method = serializers.ChoiceField(
        choices=Dream.FulfillmentMethod.choices,
        required=False,
    )
    min_price = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0"),
        required=False,
    )
    max_price = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0"),
        required=False,
    )
    ids = serializers.CharField(
        required=False,
        max_length=2100,
    )

    def validate_ids(self, value):
        try:
            ids = [
                int(item.strip())
                for item in value.split(",")
            ]
        except ValueError:
            raise serializers.ValidationError(
                "ID повинні бути цілими числами через кому."
            )

        if len(ids) > 100:
            raise serializers.ValidationError(
                "Можна передати не більше 100 ID."
            )

        if any(
            item <= 0 or item > 9223372036854775807
            for item in ids
        ):
            raise serializers.ValidationError(
                "Передано некоректний ID."
            )

        return ids

    def validate(self, attrs):
        min_price = attrs.get("min_price")
        max_price = attrs.get("max_price")

        if (
            min_price is not None
            and max_price is not None
            and min_price > max_price
        ):
            raise serializers.ValidationError(
                {
                    "min_price": (
                        "Мінімальний бюджет не може бути "
                        "більшим за максимальний."
                    )
                }
            )

        return attrs


def filter_dreams(queryset, params):
    serializer = DreamFilterSerializer(data=params)
    serializer.is_valid(raise_exception=True)

    filters = serializer.validated_data

    if search := filters.get("search"):
        queryset = queryset.filter(
            title__icontains=search
        )

    if category := filters.get("category"):
        queryset = queryset.filter(
            recipient_category=category
        )

    if method := filters.get("fulfillment_method"):
        queryset = queryset.filter(
            fulfillment_method=method
        )

    if "min_price" in filters:
        queryset = queryset.filter(
            budget__gte=filters["min_price"]
        )

    if "max_price" in filters:
        queryset = queryset.filter(
            budget__lte=filters["max_price"]
        )

    if "ids" in filters:
        queryset = queryset.filter(
            id__in=filters["ids"]
        )

    return queryset
