from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import (
    APIException,
    NotAuthenticated,
    NotFound,
    ValidationError,
)

from dream.models import (
    Dream,
    Reservation,
    ReservationCancellationRequest,
)


def validate_reservation_dream(
    *,
    dream: Dream,
    user,
) -> None:
    if dream.user_id == user.pk:
        raise ValidationError(
            "Ви не можете зарезервувати власну мрію."
        )

    if dream.status != Dream.Status.PUBLISHED:
        raise ValidationError(
            "Ця мрія недоступна для резервування."
        )

    if dream.fulfillment_method != Dream.FulfillmentMethod.DELIVERY:
        raise ValidationError(
            "Резервування доступне лише для доставки подарунків."
        )


@transaction.atomic
def create_reservation(
    *,
    dream_id: int,
    user,
) -> Reservation:
    if not user.is_authenticated:
        raise NotAuthenticated()

    try:
        dream = Dream.objects.select_for_update().get(
            pk=dream_id,
            deleted_at__isnull=True,
        )
    except Dream.DoesNotExist as exc:
        raise NotFound("Мрію не знайдено.") from exc

    validate_reservation_dream(
        dream=dream,
        user=user,
    )

    reservation = Reservation.objects.create(
        dream=dream,
        user=user,
        email=user.email,
        status=Reservation.Status.ACTIVE,
    )

    dream.status = Dream.Status.RESERVED

    dream.save(
        update_fields=[
            "status",
            "updated_at",
        ]
    )

    return reservation


def resolve_pending_requests(
    *,
    reservation: Reservation,
) -> None:
    ReservationCancellationRequest.objects.filter(
        reservation=reservation,
        status=ReservationCancellationRequest.Status.PENDING,
    ).update(
        status=ReservationCancellationRequest.Status.RESOLVED,
        reviewed_at=timezone.now(),
    )


def _release_reservation(
    *,
    reservation: Reservation,
) -> Reservation:
    dream = reservation.dream

    reservation.status = Reservation.Status.CANCELLED
    reservation.cancelled_at = timezone.now()

    reservation.save(
        update_fields=[
            "status",
            "cancelled_at",
            "updated_at",
        ]
    )

    dream.status = Dream.Status.PUBLISHED

    dream.save(
        update_fields=[
            "status",
            "updated_at",
        ]
    )

    resolve_pending_requests(reservation=reservation)

    return reservation


class ReservationBusy(APIException):
    status_code = 409
    default_detail = "Резервування зараз змінюється. Повторіть запит."
    default_code = "reservation_busy"


def release_reservation_for_deletion(*, dream: Dream) -> None:
    active = dream.reservations.filter(status=Reservation.Status.ACTIVE)
    # The caller holds the dream lock. A concurrent cancellation may hold
    # the reservation lock while it waits for the same dream.
    reservation = active.select_for_update(skip_locked=True).first()
    if reservation is not None:
        _release_reservation(reservation=reservation)
    elif active.exists():
        raise ReservationBusy()


@transaction.atomic
def cancel_reservation(
    *,
    reservation_id: int,
    user,
) -> Reservation:
    if not user.is_authenticated:
        raise NotAuthenticated()

    try:
        reservation = (
            Reservation.objects
            .select_related("dream")
            .select_for_update(of=("self", "dream"))
            .get(
                pk=reservation_id,
                user=user,
            )
        )
    except Reservation.DoesNotExist as exc:
        raise NotFound(
            "Резервування не знайдено."
        ) from exc

    if reservation.status != Reservation.Status.ACTIVE:
        raise ValidationError(
            "Скасувати можна лише активне резервування."
        )

    if reservation.dream.status != Dream.Status.RESERVED:
        raise ValidationError(
            "Мрія більше не перебуває у резерві."
        )

    return _release_reservation(
        reservation=reservation,
    )


@transaction.atomic
def fulfill_delivery_dream(
    *,
    dream_id: int,
    user,
) -> Dream:
    if not user.is_authenticated:
        raise NotAuthenticated()

    try:
        reservation = (
            Reservation.objects
            .select_related("dream")
            .select_for_update(of=("self", "dream"))
            .get(
                dream_id=dream_id,
                dream__user=user,
                dream__deleted_at__isnull=True,
                dream__status=Dream.Status.RESERVED,
                dream__fulfillment_method=(
                    Dream.FulfillmentMethod.DELIVERY
                ),
                status=Reservation.Status.ACTIVE,
            )
        )
    except Reservation.DoesNotExist as exc:
        raise NotFound(
            "Активне резервування вашої мрії не знайдено."
        ) from exc

    dream = reservation.dream
    now = timezone.now()

    reservation.status = Reservation.Status.COMPLETED
    reservation.completed_at = now

    reservation.save(
        update_fields=[
            "status",
            "completed_at",
            "updated_at",
        ]
    )

    dream.status = Dream.Status.FULFILLED
    dream.fulfilled_at = now

    dream.save(
        update_fields=[
            "status",
            "fulfilled_at",
            "updated_at",
        ]
    )

    resolve_pending_requests(
        reservation=reservation,
    )

    return dream
