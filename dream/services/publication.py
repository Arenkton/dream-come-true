from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from dream.models import Dream


User = get_user_model()

MONTHLY_DREAM_LIMIT = 3


def validate_dream_for_publication(dream):
    errors = {}

    required_fields = {
        "title": "Вкажіть назву мрії.",
        "description": "Додайте опис мрії.",
        "budget": "Вкажіть бюджет.",
        "recipient_category": "Оберіть категорію отримувача.",
        "age": "Вкажіть вік отримувача.",
        "fulfillment_method": "Оберіть спосіб допомоги.",
    }

    for field, message in required_fields.items():
        value = getattr(dream, field)

        if isinstance(value, str):
            value = value.strip()

        if not value:
            errors[field] = message

    if dream.fulfillment_method == Dream.FulfillmentMethod.DELIVERY:
        if not dream.product_url:
            errors["product_url"] = "Вкажіть посилання на товар."

        if dream.monobank_url:
            errors["monobank_url"] = (
                "Для доставки не можна вказувати банку."
            )

    if dream.fulfillment_method == Dream.FulfillmentMethod.MONOBANK:
        if not dream.monobank_url:
            errors["monobank_url"] = (
                "Вкажіть посилання на банку monobank."
            )

        if dream.product_url:
            errors["product_url"] = (
                "Для збору коштів не можна вказувати товар."
            )

    if errors:
        raise ValidationError(errors)


def get_monthly_publication_count(user, now):
    current_date = timezone.localtime(now)

    month_start = current_date.replace(
        day=1,
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )

    if month_start.month == 12:
        next_month = month_start.replace(
            year=month_start.year + 1,
            month=1,
        )
    else:
        next_month = month_start.replace(
            month=month_start.month + 1,
        )

    return Dream.objects.filter(
        user=user,
        published_at__gte=month_start,
        published_at__lt=next_month,
    ).count()


@transaction.atomic
def publish_dream(*, dream_id, user):
    User.objects.select_for_update().get(pk=user.pk)

    try:
        dream = Dream.objects.select_for_update().get(
            pk=dream_id,
            user=user,
            deleted_at__isnull=True,
        )
    except Dream.DoesNotExist:
        raise ValidationError("Мрію не знайдено.")

    if dream.status != Dream.Status.DRAFT:
        raise ValidationError(
            "Опублікувати можна лише чернетку."
        )

    validate_dream_for_publication(dream)

    now = timezone.now()

    if dream.published_at is None:
        publication_count = get_monthly_publication_count(user, now)

        if publication_count >= MONTHLY_DREAM_LIMIT:
            raise ValidationError(
                "Ви можете опублікувати не більше "
                "трьох мрій за календарний місяць."
            )

        dream.published_at = now

    dream.status = Dream.Status.PUBLISHED

    dream.save(
        update_fields=[
            "status",
            "published_at",
            "updated_at",
        ]
    )

    return dream
