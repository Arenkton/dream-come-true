from django.utils import timezone
from django.db.models import Exists, OuterRef, Q

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied
from django.db import transaction
from drf_spectacular.utils import (
    extend_schema,
    extend_schema_view,
)

from dream.services.publication import publish_dream
from dream.services.statistics import record_dream_view
from dream.services.cancellation import create_cancellation_request
from dream.services.reservation import (
    cancel_reservation,
    create_reservation,
    fulfill_delivery_dream,
    release_reservation_for_deletion,
)
from dream.filters import DreamFilterSerializer, filter_dreams
from dream.pagination import DreamPagination
from dream.models import (
    Dream,
    Reservation,
    ReservationCancellationRequest,
    SavedDream,
)
from dream.permissions import (
    HasCompletedProfile,
    IsDreamOwner,
)
from dream.serializers import (
    DreamDetailSerializer,
    DreamListSerializer,
    DreamWriteSerializer,
    MyDreamSerializer,
    DreamPublishSerializer,
    ReservationSerializer,
    ReservationDeliverySerializer,
    CancellationRequestSerializer,
    CancellationRequestCreateSerializer,
)


@extend_schema_view(
    list=extend_schema(
        tags=["Dreams"],
        summary="Отримати каталог мрій",
        description=(
            "Повертає опубліковані мрії з підтримкою "
            "пошуку, фільтрації та пагінації."
        ),
        parameters=[DreamFilterSerializer],
    ),
    retrieve=extend_schema(
        tags=["Dreams"],
        summary="Отримати детальну інформацію про мрію",
    ),
    create=extend_schema(
        tags=["Dreams"],
        summary="Створити чернетку мрії",
        description=(
            "Доступно авторизованим користувачам "
            "із заповненим профілем."
        ),
    ),
    partial_update=extend_schema(
        tags=["Dreams"],
        summary="Редагувати мрію",
        description=(
            "Власник може змінити чернетку або опубліковану мрію. "
            "Адміністратор може змінити будь-яку мрію після публікації."
        ),
    ),
)
class DreamViewSet(viewsets.ModelViewSet):
    queryset = Dream.objects.select_related(
        "user",
        "user__profile",
        "monobank_jar",
    ).filter(deleted_at__isnull=True)

    serializer_class = DreamListSerializer
    pagination_class = DreamPagination
    lookup_value_regex = r"[0-9]+"

    http_method_names = [
        "get",
        "post",
        "patch",
        "delete",
        "head",
        "options",
    ]

    def get_queryset(self):
        queryset = super().get_queryset()

        if getattr(self, "swagger_fake_view", False):
            return queryset.none()

        user = self.request.user

        if self.action in ("list", "retrieve", "saved"):
            queryset = queryset.filter(
                status=Dream.Status.PUBLISHED,
            ).order_by("-published_at", "-id")

            if user.is_authenticated:
                saved_dreams = SavedDream.objects.filter(
                    user=user,
                    dream_id=OuterRef("pk"),
                )

                queryset = queryset.annotate(
                    is_saved=Exists(saved_dreams)
                )

            if self.action == "saved":
                return queryset.filter(
                    saved_by__user=user
                ).order_by(
                    "-saved_by__created_at",
                    "-id",
                )

            if self.action == "list":
                queryset = filter_dreams(
                    queryset,
                    self.request.query_params,
                )

            return queryset

        if self.action in ("save", "reserve"):
            return queryset.filter(
                status=Dream.Status.PUBLISHED,
            )

        if self.action in ("my_dreams", "publish"):
            return queryset.filter(user=user)

        if self.action == "moderation":
            return queryset.exclude(status=Dream.Status.DRAFT)

        if self.action in ("edit", "partial_update", "destroy"):
            allowed = Q(user=user)
            if self.action != "edit":
                queryset = queryset.select_for_update(of=("self",))
                allowed &= Q(
                    status__in=(Dream.Status.DRAFT, Dream.Status.PUBLISHED)
                )
            if user.is_staff:
                allowed |= ~Q(status=Dream.Status.DRAFT)
            return queryset.filter(allowed)

        if self.action in ("request_cancellation", "fulfill"):
            return queryset.filter(
                user=user,
                status=Dream.Status.RESERVED,
            )

        return queryset.none()

    def get_serializer_class(self):
        if self.action in (
            "create",
            "partial_update",
            "edit",
        ):
            return DreamWriteSerializer

        if self.action == "retrieve":
            return DreamDetailSerializer

        if self.action in ("my_dreams", "moderation"):
            return MyDreamSerializer

        if self.action == "publish":
            return DreamPublishSerializer

        if self.action == "reserve":
            return ReservationSerializer

        if self.action == "request_cancellation":
            return CancellationRequestCreateSerializer

        return DreamListSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [AllowAny()]

        if self.action == "create":
            return [
                IsAuthenticated(),
                HasCompletedProfile(),
            ]

        if self.action == "moderation":
            return [IsAdminUser()]

        if self.action in ("edit", "partial_update", "destroy"):
            return [IsAuthenticated(), (IsDreamOwner | IsAdminUser)()]

        if self.action in ("request_cancellation", "fulfill"):
            return [
                IsAuthenticated(),
                IsDreamOwner(),
            ]

        if self.action == "publish":
            return [
                IsAuthenticated(),
                HasCompletedProfile(),
                IsDreamOwner(),
            ]

        return [IsAuthenticated()]

    def retrieve(self, request, *args, **kwargs):
        dream = self.get_object()
        data = self.get_serializer(dream).data
        record_dream_view(request=request, dream=dream)
        return Response(data)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @extend_schema(
        tags=["Dreams"],
        summary="Отримати власні мрії",
        responses=MyDreamSerializer(many=True),
    )
    @action(detail=False, methods=["get"], url_path="my")
    def my_dreams(self, request):
        queryset = self.get_queryset()

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    @extend_schema(
        tags=["Dreams"],
        summary="Отримати список мрій для модерації",
        description=(
            "Доступно адміністраторам. Включає всі невидалені мрії, "
            "крім чернеток."
        ),
        responses=MyDreamSerializer(many=True),
    )
    @action(detail=False, methods=["get"])
    def moderation(self, request):
        return self.list(request)

    @extend_schema(
        tags=["Dreams"],
        summary="Отримати мрію для редагування",
        responses=DreamWriteSerializer,
    )
    @action(detail=True, methods=["get"], url_path="edit")
    def edit(self, request, pk=None):
        dream = self.get_object()
        serializer = self.get_serializer(dream)
        return Response(serializer.data)

    @transaction.atomic
    def partial_update(self, request, *args, **kwargs):
        return super().partial_update(
            request, *args, **kwargs
        )

    @extend_schema(
        request=None,
        responses={200: DreamDetailSerializer},
        summary="Опублікувати мрію",
    )
    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        dream = self.get_object()

        published_dream = publish_dream(
            dream_id=dream.pk,
            user=request.user,
        )

        serializer = DreamDetailSerializer(
            published_dream,
            context=self.get_serializer_context(),
        )

        return Response(serializer.data)

    @extend_schema(
        summary="Видалити мрію",
        description=(
            "Власник може видалити чернетку або опубліковану мрію. "
            "Адміністратор може видалити будь-яку мрію після публікації. "
            "Активне резервування скасовується."
        ),
        responses={204: None},
    )
    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        return super().destroy(request, *args, **kwargs)

    def perform_destroy(self, instance):
        if instance.status == Dream.Status.RESERVED:
            release_reservation_for_deletion(dream=instance)
        instance.deleted_at = timezone.now()

        instance.save(
            update_fields=[
                "deleted_at",
                "updated_at",
            ]
        )

    @extend_schema(
        tags=["Wishlist"],
        summary="Отримати збережені мрії",
        responses=DreamListSerializer(many=True),
    )
    @action(detail=False, methods=["get"])
    def saved(self, request):
        queryset = self.get_queryset()

        page = self.paginate_queryset(queryset)

        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)

        return Response(serializer.data)

    @extend_schema(
        summary="Додати мрію до збережених",
        request=None,
        responses={200: None, 201: None},
    )
    @action(detail=True, methods=["post"])
    def save(self, request, pk=None):
        dream = self.get_object()

        _, created = SavedDream.objects.get_or_create(
            user=request.user,
            dream=dream,
        )

        return Response(
            status=(
                status.HTTP_201_CREATED
                if created
                else status.HTTP_200_OK
            )
        )

    @extend_schema(
        summary="Видалити мрію зі збережених",
        responses={204: None},
    )
    @save.mapping.delete
    def unsave(self, request, pk=None):
        SavedDream.objects.filter(
            user=request.user,
            dream_id=pk,
        ).delete()

        return Response(
            status=status.HTTP_204_NO_CONTENT
        )

    @extend_schema(
        tags=["Reservations"],
        summary="Зарезервувати мрію",
        request=None,
        responses={201: ReservationSerializer},
    )
    @action(detail=True, methods=["post"])
    def reserve(self, request, pk=None):
        dream = self.get_object()

        reservation = create_reservation(
            dream_id=dream.pk,
            user=request.user,
        )

        serializer = self.get_serializer(reservation)

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(
        tags=["Cancellation Requests"],
        summary="Подати звернення щодо скасування резервування",
        request=CancellationRequestCreateSerializer,
        responses={201: CancellationRequestSerializer},
    )
    @action(
        detail=True,
        methods=["post"],
        url_path="request-cancellation",
    )
    def request_cancellation(self, request, pk=None):
        dream = self.get_object()

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        cancellation_request = create_cancellation_request(
            dream_id=dream.pk,
            user=request.user,
            reason=serializer.validated_data["reason"],
        )

        response_serializer = CancellationRequestSerializer(
            cancellation_request,
            context=self.get_serializer_context(),
        )

        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(
        tags=["Dreams"],
        summary="Підтвердити здійснення мрії",
        request=None,
        responses={200: MyDreamSerializer},
    )
    @action(detail=True, methods=["post"])
    def fulfill(self, request, pk=None):
        dream = self.get_object()

        fulfilled_dream = fulfill_delivery_dream(
            dream_id=dream.pk,
            user=request.user,
        )

        serializer = MyDreamSerializer(
            fulfilled_dream,
            context=self.get_serializer_context(),
        )

        return Response(serializer.data)


@extend_schema_view(
    list=extend_schema(
        tags=["Reservations"],
        summary="Отримати історію моєї допомоги",
    ),
    retrieve=extend_schema(
        tags=["Reservations"],
        summary="Отримати деталі резервування",
    ),
)
class ReservationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ReservationSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = DreamPagination

    queryset = Reservation.objects.select_related(
        "dream",
        "dream__user",
        "dream__user__profile",
    )

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset.none()

        return super().get_queryset().filter(
            user=self.request.user,
        ).order_by("-created_at", "-id")

    def get_serializer_class(self):
        if self.action == "delivery":
            return ReservationDeliverySerializer

        return ReservationSerializer

    @extend_schema(
        tags=["Reservations"],
        summary="Отримати дані отримувача для доставки",
        responses={200: ReservationDeliverySerializer},
    )
    @action(detail=True, methods=["get"])
    def delivery(self, request, pk=None):
        reservation = self.get_object()

        if (
            reservation.status != Reservation.Status.ACTIVE
            or reservation.dream.deleted_at is not None
            or reservation.dream.status != Dream.Status.RESERVED
        ):
            raise PermissionDenied(
                "Дані доставки доступні лише "
                "під час активного резервування."
            )

        serializer = self.get_serializer(reservation)

        return Response(
            serializer.data,
            headers={"Cache-Control": "private, no-store"},
        )

    @extend_schema(
        tags=["Reservations"],
        summary="Скасувати власне резервування",
        request=None,
        responses={200: ReservationSerializer},
    )
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        reservation = self.get_object()

        reservation = cancel_reservation(
            reservation_id=reservation.pk,
            user=request.user,
        )

        serializer = self.get_serializer(reservation)

        return Response(serializer.data)


@extend_schema_view(
    list=extend_schema(
        tags=["Cancellation Requests"],
        summary="Отримати список власних звернень",
    ),
    retrieve=extend_schema(
        tags=["Cancellation Requests"],
        summary="Отримати детальну інформацію про звернення",
    ),
)
class CancellationRequestViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CancellationRequestSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = DreamPagination

    queryset = (
        ReservationCancellationRequest.objects
        .select_related(
            "reservation",
            "reservation__dream",
        )
    )

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset.none()

        return super().get_queryset().filter(
            requested_by=self.request.user,
        ).order_by("-created_at", "-id")
