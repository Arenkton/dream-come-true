from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from dream.models import Dream, MonobankJar
from dream.services.monobank import (
    MonobankError,
    MonobankJarData,
    get_jar_by_url,
    get_jar_data,
)


def calculate_total_collected(
    previous_balance: Decimal,
    current_balance: Decimal,
    total_collected: Decimal,
) -> Decimal:
    difference = current_balance - previous_balance

    return total_collected + max(
        difference,
        Decimal("0.00"),
    )


def validate_monobank_jar(*, dream: Dream) -> MonobankJarData:
    try:
        jar_data = get_jar_by_url(dream.monobank_url)
    except MonobankError as exc:
        raise ValidationError(
            {"monobank_url": str(exc)}
        ) from exc

    if jar_data.closed:
        raise ValidationError(
            {"monobank_url": "Ця банка вже закрита."}
        )

    if jar_data.goal != dream.budget:
        raise ValidationError(
            {
                "budget": (
                    "Бюджет мрії повинен відповідати "
                    "цілі збору банки."
                )
            }
        )

    return jar_data


def connect_monobank_jar(
    *,
    dream: Dream,
    jar_data: MonobankJarData,
) -> MonobankJar:
    existing_jar = MonobankJar.objects.filter(
        dream=dream
    ).first()

    if existing_jar:
        if existing_jar.jar_id == jar_data.jar_id:
            return existing_jar

        raise ValidationError(
            {
                "monobank_url": (
                    "До цієї мрії вже підключено іншу банку."
                )
            }
        )

    now = timezone.now()

    jar, created = MonobankJar.objects.get_or_create(
        jar_id=jar_data.jar_id,
        defaults={
            "dream": dream,
            "current_balance": jar_data.balance,
            "total_collected": jar_data.balance,
            "goal": jar_data.goal,
            "is_closed": jar_data.closed,
            "completed_at": (
                now if jar_data.balance >= jar_data.goal else None
            ),
            "last_synced_at": now,
        },
    )

    if not created:
        raise ValidationError(
            {
                "monobank_url": (
                    "Ця банка вже використовується "
                    "для іншої мрії."
                )
            }
        )

    return jar


def sync_monobank_jar(*, jar: MonobankJar) -> MonobankJar:
    if not jar.is_active:
        return jar

    previous_sync = jar.last_synced_at

    jar_data = get_jar_data(jar.jar_id)

    with transaction.atomic():
        locked_jar = MonobankJar.objects.select_for_update().get(
            pk=jar.pk,
        )

        if locked_jar.last_synced_at != previous_sync:
            return locked_jar

        if not locked_jar.is_active:
            return locked_jar

        if locked_jar.jar_id != jar_data.jar_id:
            raise MonobankError(
                "Ідентифікатор банки змінився."
            )

        now = timezone.now()

        locked_jar.total_collected = calculate_total_collected(
            previous_balance=locked_jar.current_balance,
            current_balance=jar_data.balance,
            total_collected=locked_jar.total_collected,
        )

        locked_jar.current_balance = jar_data.balance
        locked_jar.is_closed = jar_data.closed
        locked_jar.last_synced_at = now

        if (
            locked_jar.is_completed
            and locked_jar.completed_at is None
        ):
            locked_jar.completed_at = now

        locked_jar.save(
            update_fields=[
                "current_balance",
                "total_collected",
                "is_closed",
                "completed_at",
                "last_synced_at",
                "updated_at",
            ]
        )

        fulfill_monobank_dream(jar=locked_jar)

        return locked_jar


def fulfill_monobank_dream(*, jar: MonobankJar) -> bool:
    if not jar.is_completed:
        return False

    now = timezone.now()

    updated = Dream.objects.filter(
        pk=jar.dream_id,
        status=Dream.Status.PUBLISHED,
        fulfillment_method=Dream.FulfillmentMethod.MONOBANK,
        deleted_at__isnull=True,
    ).update(
        status=Dream.Status.FULFILLED,
        fulfilled_at=jar.completed_at or now,
        updated_at=now,
    )

    return bool(updated)
