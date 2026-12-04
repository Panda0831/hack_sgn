from dataclasses import dataclass
from datetime import date, datetime, timedelta
from uuid import UUID

from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound

from apps.ai_agents import selectors
from apps.analytics import services as analytics_services
from apps.registry.services import (
    get_compliance_status,
    get_expiring_documents,
)


class StrictToolSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if not isinstance(data, dict):
            raise serializers.ValidationError("Objet JSON attendu.")
        if set(data) - set(self.fields):
            raise serializers.ValidationError("Arguments non autorisés.")
        return super().to_internal_value(data)


class EmptyToolArguments(StrictToolSerializer):
    pass


class DocumentToolArguments(StrictToolSerializer):
    document_id = serializers.UUIDField()


class ReferenceToolArguments(StrictToolSerializer):
    reference_id = serializers.UUIDField()


class TrafficToolArguments(StrictToolSerializer):
    from_date = serializers.DateField(required=False)
    to_date = serializers.DateField(required=False)
    zone = serializers.CharField(required=False, allow_blank=False, max_length=120)

    def validate(self, attrs):
        start = attrs.get("from_date")
        end = attrs.get("to_date")
        if (start is None) != (end is None):
            raise serializers.ValidationError(
                "from_date et to_date doivent être fournis ensemble."
            )
        if start is not None and end < start:
            raise serializers.ValidationError("Période invalide.")
        if start is not None and (end - start).days > 365:
            raise serializers.ValidationError("Période trop longue.")
        return attrs


class QuotaToolArguments(StrictToolSerializer):
    proposed_quota = serializers.IntegerField(min_value=0, max_value=1_000_000)
    zone = serializers.CharField(required=False, allow_blank=False, max_length=120)


@dataclass(frozen=True)
class ToolSpec:
    description: str
    parameters: dict
    serializer: type[serializers.Serializer]
    execute: object


class UnknownTool(ValueError):
    pass


def _vehicle_statistics(*, actor, arguments):
    vehicles = list(selectors.active_vehicles_for(actor))
    compliant = non_compliant = unknown = 0
    for vehicle in vehicles:
        state = get_compliance_status(vehicle)
        if state is True:
            compliant += 1
        elif state is False:
            non_compliant += 1
        else:
            unknown += 1
    data = {
        "active_vehicles": len(vehicles),
        "compliant": compliant,
        "non_compliant": non_compliant,
        "unknown": unknown,
    }
    return data, len(vehicles)


def _document_expiry_summary(*, actor, arguments):
    today = timezone.localdate()
    counts = {days: 0 for days in (30, 7, 1, 0)}
    for document in get_expiring_documents(days=30, at=today):
        days_until_expiry = (document.expires_on - today).days
        if days_until_expiry in counts:
            counts[days_until_expiry] += 1
    data = {
        "due_in_30_days": counts[30],
        "due_in_7_days": counts[7],
        "due_tomorrow": counts[1],
        "due_today": counts[0],
    }
    return data, sum(counts.values())


def _anomaly_summary(*, actor, arguments):
    today = timezone.localdate()
    anomalies = analytics_services.get_anomalies(
        from_date=today - timedelta(days=29),
        to_date=today,
    )
    counts = {}
    for anomaly in anomalies:
        counts[anomaly["type"]] = counts.get(anomaly["type"], 0) + 1
    return {"period_days": 30, "by_type": counts}, len(anomalies)


def _traffic_summary(*, actor, arguments):
    today = timezone.localdate()
    to_date = arguments.get("to_date", today)
    from_date = arguments.get("from_date", to_date - timedelta(days=29))
    result = analytics_services.get_traffic_summary(
        from_date=from_date,
        to_date=to_date,
        zone=arguments.get("zone"),
    )
    return result, result["observations"]


def _quota_scenario(*, actor, arguments):
    result = analytics_services.simulate_quota(
        actor=actor,
        proposed_quota=arguments["proposed_quota"],
        zone=arguments.get("zone"),
    )
    return result, result["current_active"]


def _document_status(*, actor, arguments):
    document = selectors.document_for_review(arguments["document_id"])
    if document is None:
        raise NotFound()
    target_status = (
        document.vehicle.status if document.vehicle_id else document.driver.status
    )
    result = {
        "document_type": document.type,
        "document_status": document.status,
        "expires_on": document.expires_on.isoformat(),
        "expired": document.expires_on < timezone.localdate(),
        "registered_entity_status": target_status,
        "vehicle_compliance": (
            get_compliance_status(document.vehicle)
            if document.vehicle_id
            else None
        ),
    }
    return result, 1


def _reference_evidence(*, actor, arguments):
    result = selectors.record_evidence_for(arguments["reference_id"])
    if not result["reference_exists"]:
        raise NotFound()
    return result, len(result["suspected_duplicate_groups"])


NO_ARGUMENTS_SCHEMA = {"type": "OBJECT", "properties": {}, "required": []}

TOOL_SPECS = {
    "get_vehicle_statistics": ToolSpec(
        description="Compte le parc actif et ses états de conformité.",
        parameters=NO_ARGUMENTS_SCHEMA,
        serializer=EmptyToolArguments,
        execute=_vehicle_statistics,
    ),
    "get_document_expiry_summary": ToolSpec(
        description="Compte les documents actifs proches de l'échéance, sans données personnelles.",
        parameters=NO_ARGUMENTS_SCHEMA,
        serializer=EmptyToolArguments,
        execute=_document_expiry_summary,
    ),
    "get_anomaly_summary": ToolSpec(
        description="Compte les anomalies suspectées sur les 30 derniers jours.",
        parameters=NO_ARGUMENTS_SCHEMA,
        serializer=EmptyToolArguments,
        execute=_anomaly_summary,
    ),
    "get_traffic_summary": ToolSpec(
        description="Retourne uniquement les comptages observés sur une période et zone.",
        parameters={
            "type": "OBJECT",
            "properties": {
                "from_date": {"type": "STRING", "format": "date"},
                "to_date": {"type": "STRING", "format": "date"},
                "zone": {"type": "STRING", "maxLength": 120},
            },
            "required": [],
        },
        serializer=TrafficToolArguments,
        execute=_traffic_summary,
    ),
    "simulate_quota": ToolSpec(
        description="Calcule un écart de quota déterministe sans modifier les données.",
        parameters={
            "type": "OBJECT",
            "properties": {
                "proposed_quota": {
                    "type": "INTEGER",
                    "minimum": 0,
                    "maximum": 1_000_000,
                },
                "zone": {"type": "STRING", "maxLength": 120},
            },
            "required": ["proposed_quota"],
        },
        serializer=QuotaToolArguments,
        execute=_quota_scenario,
    ),
    "get_document_status": ToolSpec(
        description="Vérifie les métadonnées et échéances d'un document du registre.",
        parameters={
            "type": "OBJECT",
            "properties": {"document_id": {"type": "STRING", "format": "uuid"}},
            "required": ["document_id"],
        },
        serializer=DocumentToolArguments,
        execute=_document_status,
    ),
    "get_reference_evidence": ToolSpec(
        description="Recherche les groupes de doublons concernant une référence du registre.",
        parameters={
            "type": "OBJECT",
            "properties": {"reference_id": {"type": "STRING", "format": "uuid"}},
            "required": ["reference_id"],
        },
        serializer=ReferenceToolArguments,
        execute=_reference_evidence,
    ),
}


def execute_tool(*, name, arguments, actor):
    spec = TOOL_SPECS.get(name)
    if spec is None:
        raise UnknownTool(name)
    serializer = spec.serializer(data=arguments)
    serializer.is_valid(raise_exception=True)
    result, count = spec.execute(actor=actor, arguments=serializer.validated_data)
    return _json_safe(result), {"tool": name, "count": count}


def _json_safe(value):
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    return value


def function_declarations(tool_names):
    return [
        {
            "name": name,
            "description": TOOL_SPECS[name].description,
            "parameters": TOOL_SPECS[name].parameters,
        }
        for name in tool_names
    ]
