from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from django.db import transaction
from drf_spectacular.utils import (
    extend_schema,
    extend_schema_view,
)

from dream.services.publication import publish_dream
from dream.filters import DreamFilterSerializer, filter_dreams
from dream.pagination import DreamPagination
from dream.models import Dream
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
        summary="Отримати каталог мрій",
        parameters=[DreamFilterSerializer],
    ),
)
class DreamViewSet(viewsets.ModelViewSet):
    queryset = Dream.objects.select_related(
        "user",
        "user__profile",
    ).filter(deleted_at__isnull=True)

    serializer_class = DreamListSerializer
    pagination_class = DreamPagination

    http_method_names = [
        "get",
        "post",
        "patch",
        "head",
        "options",
    ]

    def get_queryset(self):
        queryset = super().get_queryset()

        if getattr(self, "swagger_fake_view", False):
            return queryset.none()

        if self.action in ("list", "retrieve"):
            queryset = queryset.filter(
                status=Dream.Status.PUBLISHED,
            ).order_by("-published_at", "-id")

            if self.action == "list":
                queryset = filter_dreams(
                    queryset,
                    self.request.query_params,
                )

            return queryset

        if self.action in ("my_dreams", "edit", "publish"):
            return queryset.filter(user=self.request.user)

        if self.action == "partial_update":
            return queryset.select_for_update(
                of=("self",),
            ).filter(
                user=self.request.user,
                status=Dream.Status.DRAFT,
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

        if self.action in ("partial_update", "edit"):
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

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=False, methods=["get"], url_path="my")
    def my_dreams(self, request):
        queryset = self.get_queryset()

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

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
