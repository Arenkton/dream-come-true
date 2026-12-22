from django.utils import timezone
from django.db.models import Exists, OuterRef

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from django.db import transaction
from drf_spectacular.utils import (
    extend_schema,
    extend_schema_view,
)

from dream.services.publication import publish_dream
from dream.services.statistics import record_dream_view
from dream.filters import DreamFilterSerializer, filter_dreams
from dream.pagination import DreamPagination
from dream.models import Dream, SavedDream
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
        summary="Редагувати власну мрію",
        description=(
            "Доступно для чернеток та опублікованих мрій."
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

        if self.action == "save":
            return queryset.filter(
                status=Dream.Status.PUBLISHED,
            )

        if self.action in ("my_dreams", "edit", "publish"):
            return queryset.filter(user=user)

        if self.action in ("partial_update", "destroy"):
            return queryset.select_for_update(
                of=("self",),
            ).filter(
                user=user,
                status__in=[
                    Dream.Status.DRAFT,
                    Dream.Status.PUBLISHED,
                ],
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

        if self.action == "my_dreams":
            return MyDreamSerializer

        if self.action == "publish":
            return DreamPublishSerializer

        return DreamListSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [AllowAny()]

        if self.action == "create":
            return [
                IsAuthenticated(),
                HasCompletedProfile(),
            ]

        if self.action in ("partial_update", "edit", "destroy"):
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
        summary="Видалити власну мрію",
        responses={204: None},
    )
    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        return super().destroy(request, *args, **kwargs)

    def perform_destroy(self, instance):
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
