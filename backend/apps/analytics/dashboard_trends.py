from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Count
from django.db.models.functions import TruncMonth
from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.permissions import AnalyticsPermission
from apps.control.models import Inspection
from apps.registry.models import Vehicle

LOCAL_ZONE = ZoneInfo("Indian/Antananarivo")


class DashboardTrendsQuerySerializer(serializers.Serializer):
    from_date = serializers.DateField()
    to_date = serializers.DateField()
    zone = serializers.CharField(required=False, allow_blank=True, trim_whitespace=True)

    def to_internal_value(self, data):
        mapped = data.copy()
        if "from" in mapped:
            mapped["from_date"] = mapped["from"]
        if "to" in mapped:
            mapped["to_date"] = mapped["to"]
        return super().to_internal_value(mapped)

    def validate(self, attrs):
        from_date = attrs["from_date"]
        to_date = attrs["to_date"]
        if from_date > to_date:
            raise ValidationError({"to": "La date de fin doit suivre la date de début."})
        if (to_date - from_date).days > 366 * 5:
            raise ValidationError({"to": "La période ne peut pas dépasser cinq ans."})
        return attrs


class FleetMonthSerializer(serializers.Serializer):
    month = serializers.CharField()
    tuk_tuk = serializers.IntegerField()
    cyclo_pousse = serializers.IntegerField()


class InspectionMonthSerializer(serializers.Serializer):
    month = serializers.CharField()
    compliant = serializers.IntegerField()
    non_compliant = serializers.IntegerField()
    unknown = serializers.IntegerField()


class DashboardTrendsResponseSerializer(serializers.Serializer):
    fleet = FleetMonthSerializer(many=True)
    inspections = InspectionMonthSerializer(many=True)


def _months_between(from_date: date, to_date: date) -> list[date]:
    month = date(from_date.year, from_date.month, 1)
    months = []
    while month <= to_date:
        months.append(month)
        month = (
            date(month.year + 1, 1, 1)
            if month.month == 12
            else date(month.year, month.month + 1, 1)
        )
    return months


class DashboardTrendsView(APIView):
    permission_classes = (AnalyticsPermission,)
    http_method_names = ["get"]

    @extend_schema(
        tags=["analytics"],
        parameters=[
            OpenApiParameter("from", OpenApiTypes.DATE, OpenApiParameter.QUERY, required=True),
            OpenApiParameter("to", OpenApiTypes.DATE, OpenApiParameter.QUERY, required=True),
            OpenApiParameter("zone", OpenApiTypes.STR, OpenApiParameter.QUERY),
        ],
        responses={200: DashboardTrendsResponseSerializer},
    )
    def get(self, request):
        query = DashboardTrendsQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        from_date = query.validated_data["from_date"]
        to_date = query.validated_data["to_date"]
        zone = query.validated_data.get("zone", "")
        months = _months_between(from_date, to_date)
        month_keys = {month.strftime("%Y-%m"): month for month in months}
        start = datetime.combine(from_date, time.min, LOCAL_ZONE)
        until = datetime.combine(to_date + timedelta(days=1), time.min, LOCAL_ZONE)

        vehicles = Vehicle.objects.all()
        if zone:
            vehicles = vehicles.filter(declared_zone=zone)

        fleet_totals = {"TUK_TUK": 0, "CYCLO_POUSSE": 0}
        for row in (
            vehicles.filter(created_at__lt=start)
            .values("type")
            .annotate(total=Count("pk"))
        ):
            if row["type"] in fleet_totals:
                fleet_totals[row["type"]] = row["total"]

        fleet_additions = {}
        for row in (
            vehicles.filter(created_at__gte=start, created_at__lt=until)
            .annotate(month=TruncMonth("created_at", tzinfo=LOCAL_ZONE))
            .values("month", "type")
            .annotate(total=Count("pk"))
        ):
            key = row["month"].strftime("%Y-%m")
            fleet_additions[(key, row["type"])] = row["total"]

        fleet = []
        for key in month_keys:
            fleet_totals["TUK_TUK"] += fleet_additions.get((key, "TUK_TUK"), 0)
            fleet_totals["CYCLO_POUSSE"] += fleet_additions.get((key, "CYCLO_POUSSE"), 0)
            fleet.append(
                {
                    "month": key,
                    "tuk_tuk": fleet_totals["TUK_TUK"],
                    "cyclo_pousse": fleet_totals["CYCLO_POUSSE"],
                }
            )

        inspections_query = Inspection.objects.filter(
            inspected_at__gte=start,
            inspected_at__lt=until,
        )
        if zone:
            inspections_query = inspections_query.filter(vehicle__declared_zone=zone)
        inspection_totals = {}
        for row in (
            inspections_query.annotate(month=TruncMonth("inspected_at", tzinfo=LOCAL_ZONE))
            .values("month", "result")
            .annotate(total=Count("pk"))
        ):
            key = row["month"].strftime("%Y-%m")
            inspection_totals[(key, row["result"])] = row["total"]

        inspections = [
            {
                "month": key,
                "compliant": inspection_totals.get((key, "COMPLIANT"), 0),
                "non_compliant": inspection_totals.get((key, "NON_COMPLIANT"), 0),
                "unknown": inspection_totals.get((key, "UNKNOWN"), 0),
            }
            for key in month_keys
        ]
        return Response(
            DashboardTrendsResponseSerializer(
                {"fleet": fleet, "inspections": inspections}
            ).data
        )
