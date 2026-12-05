from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics import services
from apps.analytics.permissions import AnalyticsPermission
from apps.analytics.serializers import (
    AnalyticsSummarySerializer,
    AnomaliesQuerySerializer,
    AnomalySerializer,
    DriversQuerySerializer,
    DriversSummarySerializer,
    HeatmapQuerySerializer,
    HeatmapSerializer,
    InspectionFrequencyQuerySerializer,
    InspectionFrequencySerializer,
    OverviewQuerySerializer,
    PaginatedAnomaliesSerializer,
    SimulationResponseSerializer,
    SimulationSerializer,
    TrafficQuerySerializer,
    TrafficSummarySerializer,
)
from apps.core.api import ErrorSerializer
from apps.core.pagination import StandardPagination

ERROR_RESPONSES = {
    400: ErrorSerializer,
    401: ErrorSerializer,
    403: ErrorSerializer,
    404: ErrorSerializer,
    405: ErrorSerializer,
}


def _validated_query(serializer_class, request):
    serializer = serializer_class(data=request.query_params)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


class AnalyticsOverviewView(APIView):
    permission_classes = (AnalyticsPermission,)
    http_method_names = ["get"]

    @extend_schema(
        tags=["analytics"],
        parameters=[OverviewQuerySerializer],
        responses={200: AnalyticsSummarySerializer, **ERROR_RESPONSES},
        description=(
            "Compte les véhicules actuellement actifs, créés dans la période, "
            "et distingue conformité connue et inconnue."
        ),
    )
    def get(self, request):
        query = _validated_query(OverviewQuerySerializer, request)
        result = services.get_overview(
            actor=request.user,
            from_date=query["from"],
            to_date=query["to"],
            zone=query.get("zone"),
        )
        return Response(AnalyticsSummarySerializer(result).data)


class AnalyticsHeatmapView(APIView):
    permission_classes = (AnalyticsPermission,)
    http_method_names = ["get"]

    @extend_schema(
        tags=["analytics"],
        parameters=[HeatmapQuerySerializer],
        responses={200: HeatmapSerializer, **ERROR_RESPONSES},
        description=(
            "Génère une collection de points regroupés en cellules GPS d’environ 100 m, "
            "avec les totaux par type. Les inspections et les comptages ne sont jamais fusionnés; "
            "une inspection est un véhicule contrôlé, pas un comptage exhaustif du trafic."
        ),
    )
    def get(self, request):
        query = _validated_query(HeatmapQuerySerializer, request)
        result = services.get_heatmap(
            actor=request.user,
            from_date=query["from"],
            to_date=query["to"],
            source=query["source"],
            zone=query.get("zone"),
        )
        return Response(HeatmapSerializer(result).data)


class AnalyticsInspectionFrequencyView(APIView):
    permission_classes = (AnalyticsPermission,)
    http_method_names = ["get"]

    @extend_schema(
        tags=["analytics"],
        parameters=[InspectionFrequencyQuerySerializer],
        responses={200: InspectionFrequencySerializer, **ERROR_RESPONSES},
        description=(
            "Compte les inspections enregistrées par zone déclarée et type de véhicule, "
            "sans exiger d'affectation active chauffeur-véhicule."
        ),
    )
    def get(self, request):
        query = _validated_query(InspectionFrequencyQuerySerializer, request)
        result = services.get_inspection_frequency(
            actor=request.user,
            from_date=query["from"],
            to_date=query["to"],
            zone=query.get("zone"),
        )
        return Response(InspectionFrequencySerializer(result).data)


class AnalyticsAnomaliesView(APIView):
    permission_classes = (AnalyticsPermission,)
    http_method_names = ["get"]
    pagination_class = StandardPagination

    @extend_schema(
        tags=["analytics"],
        parameters=[AnomaliesQuerySerializer],
        responses={200: PaginatedAnomaliesSerializer, **ERROR_RESPONSES},
        description=(
            "Liste les anomalies déterministes suspectées, calculées depuis les "
            "doublons du registre et les chevauchements déclarés."
        ),
    )
    def get(self, request):
        query = _validated_query(AnomaliesQuerySerializer, request)
        anomalies = services.get_anomalies(
            from_date=query["from"],
            to_date=query["to"],
        )
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(anomalies, request, view=self)
        return paginator.get_paginated_response(AnomalySerializer(page, many=True).data)


class AnalyticsTrafficView(APIView):
    permission_classes = (AnalyticsPermission,)
    http_method_names = ["get"]

    @extend_schema(
        tags=["analytics"],
        parameters=[TrafficQuerySerializer],
        responses={200: TrafficSummarySerializer, **ERROR_RESPONSES},
        description=(
            "Agrège uniquement les comptages Mobility Pulse sur la période et "
            "l'identifiant de zone transmis."
        ),
    )
    def get(self, request):
        query = _validated_query(TrafficQuerySerializer, request)
        result = services.get_traffic_summary(
            from_date=query["from"],
            to_date=query["to"],
            zone=query.get("zone"),
        )
        return Response(TrafficSummarySerializer(result).data)


class AnalyticsSimulationView(APIView):
    permission_classes = (AnalyticsPermission,)
    http_method_names = ["post"]

    @extend_schema(
        tags=["analytics"],
        request=SimulationSerializer,
        responses={200: SimulationResponseSerializer, **ERROR_RESPONSES},
        description=(
            "Compare arithmétiquement le quota proposé au parc actif, sans "
            "modifier les données ni produire de recommandation."
        ),
    )
    def post(self, request):
        serializer = SimulationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.simulate_quota(
            actor=request.user,
            **serializer.validated_data,
        )
        return Response(
            SimulationResponseSerializer(result).data,
            status=status.HTTP_200_OK,
        )


class AnalyticsDriversView(APIView):
    permission_classes = (AnalyticsPermission,)
    http_method_names = ["get"]

    @extend_schema(
        tags=["analytics"],
        parameters=[DriversQuerySerializer],
        responses={200: DriversSummarySerializer, **ERROR_RESPONSES},
        description=(
            "Compte les conducteurs actifs créés dans la période, leur "
            "affectation active et la conformité de leurs documents."
        ),
    )
    def get(self, request):
        query = _validated_query(DriversQuerySerializer, request)
        result = services.get_driver_statistics(
            actor=request.user,
            from_date=query["from"],
            to_date=query["to"],
            zone=query.get("zone"),
        )
        return Response(DriversSummarySerializer(result).data)
