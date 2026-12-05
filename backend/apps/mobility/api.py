from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import UserRole
from apps.core.api import ErrorSerializer
from apps.core.pagination import StandardPagination
from apps.mobility import selectors, services
from apps.mobility.permissions import MobilityPermission
from apps.mobility.selectors import (
    SHIFT_READ_ROLES,
    TRAFFIC_READ_ROLES,
)
from apps.mobility.serializers import (
    ShiftEndSerializer,
    ShiftSerializer,
    ShiftStartSerializer,
    TrafficCountCreateSerializer,
    TrafficCountSerializer,
)

ERROR_RESPONSES = {
    400: ErrorSerializer,
    401: ErrorSerializer,
    403: ErrorSerializer,
    404: ErrorSerializer,
    405: ErrorSerializer,
    409: ErrorSerializer,
}


class ShiftStartView(APIView):
    permission_classes = (MobilityPermission,)
    http_method_names = ["post"]
    allowed_roles = (UserRole.DRIVER, UserRole.OWNER)

    @extend_schema(
        tags=["mobility"],
        request=ShiftStartSerializer,
        responses={201: ShiftSerializer, **ERROR_RESPONSES},
        description=(
            "Déclare le début facultatif d'un service pour une affectation active. "
            "Un chevauchement est signalé, sans bloquer la déclaration."
        ),
    )
    def post(self, request):
        serializer = ShiftStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        shift = services.start_shift(actor=request.user, **serializer.validated_data)
        return Response(ShiftSerializer(shift).data, status=status.HTTP_201_CREATED)


class ShiftEndView(APIView):
    permission_classes = (MobilityPermission,)
    http_method_names = ["post"]
    allowed_roles = (UserRole.DRIVER, UserRole.OWNER)

    @extend_schema(
        tags=["mobility"],
        request=ShiftEndSerializer,
        responses={200: ShiftSerializer, **ERROR_RESPONSES},
        description="Termine une relève accessible au chauffeur ou propriétaire concerné.",
    )
    def post(self, request):
        serializer = ShiftEndSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        shift = services.end_shift(actor=request.user, **serializer.validated_data)
        return Response(ShiftSerializer(shift).data)


class ShiftListView(generics.ListAPIView):
    permission_classes = (MobilityPermission,)
    http_method_names = ["get"]
    read_roles = SHIFT_READ_ROLES
    pagination_class = StandardPagination
    serializer_class = ShiftSerializer

    def get_queryset(self):
        return selectors.shifts_for(self.request.user)

    @extend_schema(
        tags=["mobility"],
        responses={200: ShiftSerializer(many=True), **ERROR_RESPONSES},
        description=(
            "Liste les relèves visibles par le chauffeur, le propriétaire concerné "
            "ou la mairie."
        ),
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class TrafficCountListCreateView(generics.ListCreateAPIView):
    permission_classes = (MobilityPermission,)
    http_method_names = ["get", "post"]
    read_roles = TRAFFIC_READ_ROLES
    write_roles = (UserRole.POLICE, UserRole.MUNICIPAL_AGENT)
    pagination_class = StandardPagination

    def get_queryset(self):
        return selectors.traffic_counts_for()

    def get_serializer_class(self):
        if self.request.method == "POST":
            return TrafficCountCreateSerializer
        return TrafficCountSerializer

    @extend_schema(
        tags=["mobility"],
        responses={200: TrafficCountSerializer(many=True), **ERROR_RESPONSES},
        description="Liste paginée des observations et anciens comptages Mobility Pulse.",
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        tags=["mobility"],
        request=TrafficCountCreateSerializer,
        responses={201: TrafficCountSerializer, **ERROR_RESPONSES},
        description=(
            "Enregistre une observation qualitative géolocalisée (FLUID, NORMAL, DENSE, BLOCKED) "
            "ou accepte un ancien comptage chiffré pour compatibilité."
        ),
    )
    def post(self, request, *args, **kwargs):
        serializer = TrafficCountCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        count = services.create_traffic_count(actor=request.user, **serializer.validated_data)
        return Response(
            TrafficCountSerializer(count).data,
            status=status.HTTP_201_CREATED,
        )
