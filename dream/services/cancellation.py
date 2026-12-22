from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from dream.services.reservation import _release_reservation

from django.db import transaction
from rest_framework.exceptions import (
    NotAuthenticated,
    NotFound,
    ValidationError,
)

from dream.models import (
    Dream,
    Reservation,
    ReservationCancellationRequest,
)


@transaction.atomic
def create_cancellation_request(
    *,
    dream_id: int,
    user,
    reason: str,
) -> ReservationCancellationRequest:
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
                dream__status=Dream.Status.RESERVED,
                dream__deleted_at__isnull=True,
                status=Reservation.Status.ACTIVE,
            )
        )
    except Reservation.DoesNotExist as exc:
        raise NotFound(
            "Активне резервування вашої мрії не знайдено."
        ) from exc

    cancellation_request, created = (
        ReservationCancellationRequest.objects.get_or_create(
            reservation=reservation,
            status=ReservationCancellationRequest.Status.PENDING,
            defaults={
                "requested_by": user,
                "reason": reason,
            },
        )
    )

    if not created:
        raise ValidationError(
            "Ви вже подали звернення щодо цього резервування. "
            "Очікуйте рішення адміністратора."
        )

    return cancellation_request


@transaction.atomic
def review_cancellation_request(
    *,
    request_id: int,
    admin_user,
    decision: str,
    comment: str = "",
) -> ReservationCancellationRequest:
    if not admin_user.has_perm(
        "dream.change_reservationcancellationrequest"
    ):
        raise PermissionDenied(
            "Недостатньо прав для розгляду звернення."
        )

    allowed_decisions = (
        ReservationCancellationRequest.Status.APPROVED,
        ReservationCancellationRequest.Status.REJECTED,
    )

    if decision not in allowed_decisions:
        raise ValidationError(
            "Некоректне рішення адміністратора."
        )

    try:
        reservation_id = (
            ReservationCancellationRequest.objects
            .values_list("reservation_id", flat=True)
            .get(pk=request_id)
        )

        reservation = (
            Reservation.objects
            .select_related("dream")
            .select_for_update(of=("self", "dream"))
            .get(pk=reservation_id)
        )

        cancellation_request = (
            ReservationCancellationRequest.objects
            .select_for_update()
            .get(
                pk=request_id,
                reservation=reservation,
            )
        )

    except (
        Reservation.DoesNotExist,
        ReservationCancellationRequest.DoesNotExist,
    ) as exc:
        raise NotFound("Звернення не знайдено.") from exc

    if (
        cancellation_request.status
        != ReservationCancellationRequest.Status.PENDING
    ):
        raise ValidationError(
            "Це звернення вже розглянуто."
        )

    if reservation.status != Reservation.Status.ACTIVE:
        raise ValidationError(
            "Резервування більше не активне."
        )

    if reservation.dream.status != Dream.Status.RESERVED:
        raise ValidationError(
            "Мрія більше не перебуває у резерві."
        )

    cancellation_request.status = decision
    cancellation_request.admin_comment = comment.strip()
    cancellation_request.reviewed_by = admin_user
    cancellation_request.reviewed_at = timezone.now()

    cancellation_request.save(
        update_fields=[
            "status",
            "admin_comment",
            "reviewed_by",
            "reviewed_at",
        ]
    )

    if decision == ReservationCancellationRequest.Status.APPROVED:
        _release_reservation(reservation=reservation)

    return cancellation_request
