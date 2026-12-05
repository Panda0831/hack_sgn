from collections import Counter
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import CharField, Count, F, Q, Value
from django.db.models.functions import (
    Coalesce,
    ExtractHour,
    ExtractWeekDay,
    NullIf,
    Trim,
    TruncDate,
    TruncDay,
    TruncMonth,
    TruncWeek,
)
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.permissions import AnalyticsPermission
from apps.control.models import InspectionResult
from apps.control.selectors import inspections_for
from apps.registry.models import Status, VehicleType
from apps.registry.selectors import vehicles_for

LOCAL_ZONE = ZoneInfo("Indian/Antananarivo")
CATEGORIES = (
    VehicleType.TUK_TUK,
    VehicleType.CYCLO_POUSSE,
    "UNKNOWN",
)
RESULTS = (
    InspectionResult.COMPLIANT,
    InspectionResult.NON_COMPLIANT,
    InspectionResult.UNKNOWN,
)


class MobilityPulseQuerySerializer(serializers.Serializer):
    from_date = serializers.DateField()
    to_date = serializers.DateField()
    granularity = serializers.ChoiceField(
        choices=("day", "week", "month"),
        default="day",
        required=False,
    )
    category = serializers.ChoiceField(
        choices=(*VehicleType.values, "UNKNOWN"),
        required=False,
    )
    zone = serializers.CharField(required=False, max_length=120, trim_whitespace=True)
    result = serializers.ChoiceField(choices=InspectionResult, required=False)

    def to_internal_value(self, data):
        mapped = data.copy()
        if "from" in mapped:
            mapped["from_date"] = mapped.get("from")
            mapped.pop("from", None)
        if "to" in mapped:
            mapped["to_date"] = mapped.get("to")
            mapped.pop("to", None)
        unknown = set(mapped.keys()) - set(self.fields)
        if unknown:
            raise serializers.ValidationError(
                {key: ["Paramètre non autorisé."] for key in sorted(unknown)}
            )
        return super().to_internal_value(mapped)

    def validate(self, attrs):
        from_date, to_date = attrs["from_date"], attrs["to_date"]
        if from_date > to_date:
            raise ValidationError({"to": "La date de fin doit suivre la date de début."})
        if (to_date - from_date).days > 366 * 5:
            raise ValidationError({"to": "La période ne peut pas dépasser cinq ans."})
        return attrs


class MobilityPulseResponseSerializer(serializers.Serializer):
    period = serializers.DictField()
    last_updated_at = serializers.DateTimeField()
    filters = serializers.DictField()
    summary = serializers.DictField()
    category_distribution = serializers.ListField(child=serializers.DictField())
    trend = serializers.ListField(child=serializers.DictField())
    hourly_activity = serializers.ListField(child=serializers.DictField())
    zone_concentration = serializers.ListField(child=serializers.DictField())
    road_axes = serializers.ListField(child=serializers.DictField())
    compliance_by_category = serializers.ListField(child=serializers.DictField())
    non_compliance_reasons = serializers.ListField(child=serializers.DictField())
    weekday_hour_heatmap = serializers.DictField()
    fleet_coverage = serializers.ListField(child=serializers.DictField())
    controls_vs_unique_vehicles = serializers.ListField(child=serializers.DictField())
    non_compliance_by_zone = serializers.ListField(child=serializers.DictField())
    compliance_trend = serializers.ListField(child=serializers.DictField())
    limitations = serializers.ListField(child=serializers.CharField())


def _period_label(value, granularity):
    if granularity == "week":
        iso = value.isocalendar()
        return f"{iso.year}-W{iso.week:02d}"
    if granularity == "month":
        return value.strftime("%Y-%m")
    return value.isoformat()


def _period_keys(from_date, to_date, granularity):
    if granularity == "day":
        current = from_date
        step = timedelta(days=1)
    elif granularity == "week":
        current = from_date - timedelta(days=from_date.weekday())
        last = to_date - timedelta(days=to_date.weekday())
        step = timedelta(days=7)
    else:
        current = date(from_date.year, from_date.month, 1)
        last = date(to_date.year, to_date.month, 1)
        step = None

    result = []
    while current <= (last if granularity != "day" else to_date):
        result.append((current, _period_label(current, granularity)))
        if granularity == "month":
            current = (
                date(current.year + 1, 1, 1)
                if current.month == 12
                else date(current.year, current.month + 1, 1)
            )
        else:
            current += step
    return result


def _period_trunc(granularity):
    return {"day": TruncDay, "week": TruncWeek, "month": TruncMonth}[granularity]


def _category_filter(queryset, category):
    if category == "UNKNOWN":
        return queryset.filter(vehicle__isnull=True)
    return queryset.filter(vehicle__type=category)


def _category_label(category):
    return {
        VehicleType.TUK_TUK: "Tuk-tuk",
        VehicleType.CYCLO_POUSSE: "Cyclo-pousse",
        "UNKNOWN": "Catégorie inconnue",
    }[category]


def get_mobility_pulse(
    *,
    actor,
    from_date,
    to_date,
    granularity="day",
    category=None,
    zone=None,
    result=None,
):
    start = datetime.combine(from_date, time.min, LOCAL_ZONE)
    until = datetime.combine(to_date + timedelta(days=1), time.min, LOCAL_ZONE)
    base = inspections_for(actor).filter(inspected_at__gte=start, inspected_at__lt=until)
    if category:
        base = _category_filter(base, category)
    if zone:
        normalized_zone = zone.strip()
        base = base.filter(vehicle__declared_zone__iexact=normalized_zone)
    if result:
        base = base.filter(result=result)

    categories = {}
    for row in base.values("vehicle__type").annotate(total=Count("id")):
        categories[row["vehicle__type"] or "UNKNOWN"] = row["total"]
    category_distribution = [
        {
            "category": item,
            "label": _category_label(item),
            "count": categories.get(item, 0),
        }
        for item in CATEGORIES
    ]

    period_rows = _period_keys(from_date, to_date, granularity)
    period_totals = {}
    trunc = _period_trunc(granularity)
    for row in (
        base.annotate(period=trunc("inspected_at", tzinfo=LOCAL_ZONE))
        .values("period", "vehicle__type")
        .annotate(total=Count("id"))
    ):
        value = row["period"].date() if isinstance(row["period"], datetime) else row["period"]
        label = (
            f"{value.isocalendar().year}-W{value.isocalendar().week:02d}"
            if granularity == "week"
            else value.strftime("%Y-%m") if granularity == "month" else value.isoformat()
        )
        period_totals[(label, row["vehicle__type"] or "UNKNOWN")] = row["total"]
    trend = [
        {
            "period": label,
            "tuk_tuk": period_totals.get((label, VehicleType.TUK_TUK), 0),
            "cyclo_pousse": period_totals.get((label, VehicleType.CYCLO_POUSSE), 0),
            "unknown": period_totals.get((label, "UNKNOWN"), 0),
        }
        for _, label in period_rows
    ]

    hourly = {}
    for row in (
        base.annotate(local_hour=ExtractHour("inspected_at", tzinfo=LOCAL_ZONE))
        .values("local_hour", "vehicle__type")
        .annotate(total=Count("id"))
    ):
        key = (row["local_hour"], row["vehicle__type"] or "UNKNOWN")
        hourly[key] = row["total"]
    hourly_activity = [
        {
            "hour": hour,
            "tuk_tuk": hourly.get((hour, VehicleType.TUK_TUK), 0),
            "cyclo_pousse": hourly.get((hour, VehicleType.CYCLO_POUSSE), 0),
            "unknown": hourly.get((hour, "UNKNOWN"), 0),
        }
        for hour in range(24)
    ]
    peak_hour = max(
        hourly_activity,
        key=lambda item: item["tuk_tuk"] + item["cyclo_pousse"] + item["unknown"],
    )
    has_observations = any(
        item["tuk_tuk"] + item["cyclo_pousse"] + item["unknown"] for item in hourly_activity
    )

    zone_rows = (
        base.annotate(
            registered_zone=Coalesce(
                NullIf(Trim(F("vehicle__declared_zone")), Value("")),
                Value("Zone non renseignée"),
                output_field=CharField(),
            )
        )
        .values("registered_zone")
        .annotate(
            total=Count("id"),
            tuk_tuk=Count("id", filter=Q(vehicle__type=VehicleType.TUK_TUK)),
            cyclo_pousse=Count("id", filter=Q(vehicle__type=VehicleType.CYCLO_POUSSE)),
            compliant=Count("id", filter=Q(result=InspectionResult.COMPLIANT)),
            non_compliant=Count("id", filter=Q(result=InspectionResult.NON_COMPLIANT)),
            unknown_result=Count("id", filter=Q(result=InspectionResult.UNKNOWN)),
        )
        .order_by("-total", "registered_zone")
    )
    zone_concentration = [
        {
            "zone": row["registered_zone"],
            "total": row["total"],
            "tuk_tuk": row["tuk_tuk"],
            "cyclo_pousse": row["cyclo_pousse"],
        }
        for row in zone_rows
    ]
    non_compliance_by_zone = []
    for row in zone_rows:
        determined = row["compliant"] + row["non_compliant"]
        non_compliance_by_zone.append(
            {
            "zone": row["registered_zone"],
                "non_compliant": row["non_compliant"],
                "determined": determined,
                "unknown": row["unknown_result"],
                "rate": round(row["non_compliant"] / determined * 100, 2)
                if determined
                else None,
                "small_sample": determined < 10,
            }
        )

    results_by_category = {}
    for row in base.values("vehicle__type", "result").annotate(total=Count("id")):
        results_by_category[(row["vehicle__type"] or "UNKNOWN", row["result"])] = row["total"]
    compliance_by_category = []
    for item in CATEGORIES:
        compliant = results_by_category.get((item, InspectionResult.COMPLIANT), 0)
        non_compliant = results_by_category.get((item, InspectionResult.NON_COMPLIANT), 0)
        unknown_result = results_by_category.get((item, InspectionResult.UNKNOWN), 0)
        determined = compliant + non_compliant
        compliance_by_category.append(
            {
                "category": item,
                "label": _category_label(item),
                "compliant": compliant,
                "non_compliant": non_compliant,
                "unknown": unknown_result,
                "determined": determined,
                "compliance_rate": round(compliant / determined * 100, 2)
                if determined
                else None,
            }
        )

    reason_counts = Counter()
    for codes in base.filter(result=InspectionResult.NON_COMPLIANT).values_list(
        "reason_codes", flat=True
    ).iterator(chunk_size=1000):
        if isinstance(codes, list):
            reason_counts.update(code for code in codes if isinstance(code, str) and code)
    non_compliance_reasons = [
        {"code": code, "count": count}
        for code, count in sorted(reason_counts.items(), key=lambda item: (-item[1], item[0]))
    ]

    heatmap_rows = {}
    for row in (
        base.annotate(
            weekday=ExtractWeekDay("inspected_at", tzinfo=LOCAL_ZONE),
            hour=ExtractHour("inspected_at", tzinfo=LOCAL_ZONE),
        )
        .values("weekday", "hour", "vehicle__type")
        .annotate(total=Count("id"))
    ):
        weekday = (row["weekday"] + 5) % 7
        key = (weekday, row["hour"], row["vehicle__type"] or "UNKNOWN")
        heatmap_rows[key] = row["total"]
    heatmap_cells = [
        {
            "weekday": weekday,
            "hour": hour,
            "tuk_tuk": heatmap_rows.get((weekday, hour, VehicleType.TUK_TUK), 0),
            "cyclo_pousse": heatmap_rows.get((weekday, hour, VehicleType.CYCLO_POUSSE), 0),
            "unknown": heatmap_rows.get((weekday, hour, "UNKNOWN"), 0),
        }
        for weekday in range(7)
        for hour in range(24)
    ]
    observed_days = (
        base.annotate(local_day=TruncDate("inspected_at", tzinfo=LOCAL_ZONE))
        .values("local_day")
        .distinct()
        .count()
    )

    unique_by_category = {}
    for row in base.values("vehicle__type").annotate(
        controls=Count("id"),
        unique_vehicles=Count("vehicle_id", distinct=True),
    ):
        unique_by_category[row["vehicle__type"] or "UNKNOWN"] = row
    controls_vs_unique = [
        {
            "category": item,
            "label": _category_label(item),
            "controls": unique_by_category.get(item, {}).get("controls", 0),
            "unique_vehicles": unique_by_category.get(item, {}).get("unique_vehicles", 0),
        }
        for item in CATEGORIES
    ]

    fleet_totals = {
        row["type"]: row["total"]
        for row in vehicles_for(actor)
        .filter(status=Status.ACTIVE)
        .values("type")
        .annotate(total=Count("id"))
    }
    active_unique = {
        row["vehicle__type"]: row["total"]
        for row in base.filter(vehicle__status=Status.ACTIVE)
        .values("vehicle__type")
        .annotate(total=Count("vehicle_id", distinct=True))
    }
    fleet_coverage = []
    for item in CATEGORIES[:2]:
        numerator = active_unique.get(item, 0)
        denominator = fleet_totals.get(item, 0)
        fleet_coverage.append(
            {
                "category": item,
                "label": _category_label(item),
                "controlled_unique": numerator,
                "active_fleet": denominator,
                "reference_date": timezone.localdate().isoformat(),
                "coverage_rate": round(numerator / denominator * 100, 2)
                if denominator
                else None,
            }
        )

    compliance_trend = []
    grouped_results = {}
    for row in (
        base.annotate(period=trunc("inspected_at", tzinfo=LOCAL_ZONE))
        .values("period", "vehicle__type", "result")
        .annotate(total=Count("id"))
    ):
        value = row["period"].date() if isinstance(row["period"], datetime) else row["period"]
        label = (
            f"{value.isocalendar().year}-W{value.isocalendar().week:02d}"
            if granularity == "week"
            else value.strftime("%Y-%m") if granularity == "month" else value.isoformat()
        )
        grouped_results[(label, row["vehicle__type"] or "UNKNOWN", row["result"])] = row[
            "total"
        ]
    for _, label in period_rows:
        for item in CATEGORIES:
            compliant = grouped_results.get((label, item, InspectionResult.COMPLIANT), 0)
            non_compliant = grouped_results.get(
                (label, item, InspectionResult.NON_COMPLIANT), 0
            )
            determined = compliant + non_compliant
            compliance_trend.append(
                {
                    "period": label,
                    "category": item,
                    "compliant": compliant,
                    "non_compliant": non_compliant,
                    "determined": determined,
                    "rate": round(compliant / determined * 100, 2) if determined else None,
                }
            )

    total = sum(item["count"] for item in category_distribution)
    unique_vehicles = base.exclude(vehicle__isnull=True).values("vehicle_id").distinct().count()
    top_zone = zone_concentration[0]["zone"] if zone_concentration else None
    top_axis = None
    road_axes = []
    limitations = [
        "Une observation correspond à un contrôle enregistré, pas à un véhicule compté dans le trafic.",
        "Les créneaux horaires décrivent l'activité des contrôles, pas les heures de pointe de toute la circulation.",
        "Les zones proviennent du libellé déclaré au dossier du véhicule et ne sont pas des zones géographiques vérifiées.",
        "Aucune donnée d'axe routier vérifiée n'est disponible ; aucun axe n'est inféré depuis les coordonnées.",
        "La couverture compare les véhicules distincts contrôlés au parc actuellement actif à la date de référence.",
        "Les contrôles sans véhicule restent comptés dans la catégorie inconnue ; un véhicule unique exige un identifiant véhicule.",
    ]
    return {
        "period": {"from": from_date.isoformat(), "to": to_date.isoformat()},
        "last_updated_at": timezone.now(),
        "filters": {
            "granularity": granularity,
            "category": category,
            "zone": zone,
            "result": result,
        },
        "summary": {
            "total_controls": total,
            "tuk_tuk_controls": categories.get(VehicleType.TUK_TUK, 0),
            "cyclo_pousse_controls": categories.get(VehicleType.CYCLO_POUSSE, 0),
            "unknown_category_controls": categories.get("UNKNOWN", 0),
            "unique_vehicles": unique_vehicles,
            "top_zone": top_zone,
            "top_road_axis": top_axis,
            "peak_observed_hour": peak_hour["hour"] if has_observations else None,
        },
        "category_distribution": category_distribution,
        "trend": trend,
        "hourly_activity": hourly_activity,
        "zone_concentration": zone_concentration,
        "road_axes": road_axes,
        "compliance_by_category": compliance_by_category,
        "non_compliance_reasons": non_compliance_reasons,
        "weekday_hour_heatmap": {
            "period": {"from": from_date.isoformat(), "to": to_date.isoformat()},
            "observed_days": observed_days,
            "data_available": True,
            "cells": heatmap_cells,
        },
        "fleet_coverage": fleet_coverage,
        "controls_vs_unique_vehicles": controls_vs_unique,
        "non_compliance_by_zone": non_compliance_by_zone,
        "compliance_trend": compliance_trend,
        "limitations": limitations,
    }


class MobilityPulseView(APIView):
    permission_classes = (AnalyticsPermission,)
    http_method_names = ["get"]

    @extend_schema(
        tags=["analytics"],
        parameters=[
            OpenApiParameter("from", OpenApiTypes.DATE, OpenApiParameter.QUERY, required=True),
            OpenApiParameter("to", OpenApiTypes.DATE, OpenApiParameter.QUERY, required=True),
            OpenApiParameter("granularity", OpenApiTypes.STR, OpenApiParameter.QUERY),
            OpenApiParameter("category", OpenApiTypes.STR, OpenApiParameter.QUERY),
            OpenApiParameter("zone", OpenApiTypes.STR, OpenApiParameter.QUERY),
            OpenApiParameter("result", OpenApiTypes.STR, OpenApiParameter.QUERY),
        ],
        responses={200: MobilityPulseResponseSerializer},
        description=(
            "Agrégats Mobility Pulse calculés exclusivement depuis les inspections. "
            "Les zones sont des libellés déclarés; les axes routiers ne sont pas "
            "renseignés tant qu'aucune donnée OSM validée n'est disponible."
        ),
    )
    def get(self, request):
        query = MobilityPulseQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        values = query.validated_data
        data = get_mobility_pulse(
            actor=request.user,
            from_date=values["from_date"],
            to_date=values["to_date"],
            granularity=values.get("granularity", "day"),
            category=values.get("category"),
            zone=values.get("zone"),
            result=values.get("result"),
        )
        return Response(MobilityPulseResponseSerializer(data).data)
