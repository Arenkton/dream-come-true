from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from delivery.serializers import (
    BranchSearchSerializer,
    BranchSerializer,
)
from delivery.services.nova_post import search_branches


class BranchSearchView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        summary="Search Nova Post branches",
        description=(
            "Search active postal and cargo branches in Ukraine "
            "by city, branch number or street name. "
            "Returns up to 15 results."
        ),
        parameters=[BranchSearchSerializer],
        responses={200: BranchSerializer(many=True)},
        tags=["Delivery"],
    )
    def get(self, request):
        serializer = BranchSearchSerializer(
            data=request.query_params
        )
        serializer.is_valid(raise_exception=True)

        query = serializer.validated_data["search"]
        branches = search_branches(query)

        return Response(
            BranchSerializer(branches, many=True).data
        )
