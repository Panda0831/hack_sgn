from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.ai_agents.models import AgentRun


class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if not isinstance(data, dict):
            raise serializers.ValidationError("Objet JSON attendu.")
        unknown = set(data) - set(self.fields)
        if unknown:
            raise serializers.ValidationError(
                {"non_field_errors": ["Champ(s) non autorisé(s)."]}
            )
        return super().to_internal_value(data)


class QuestionSerializer(StrictSerializer):
    question = serializers.CharField(
        min_length=1,
        max_length=2000,
        trim_whitespace=True,
    )


class DateRangeInputMixin:
    def to_internal_value(self, data):
        if isinstance(data, dict):
            if {"from_date", "to_date"} & data.keys():
                raise serializers.ValidationError(
                    {"non_field_errors": ["Utilisez les champs from et to."]}
                )
            data = data.copy()
            for external_name in ("from", "to"):
                if external_name in data:
                    data[f"{external_name}_date"] = data.pop(external_name)
        return super().to_internal_value(data)


class DocumentQuerySerializer(StrictSerializer):
    document_id = serializers.UUIDField(required=False)
    entity_type = serializers.ChoiceField(
        choices=("DRIVER", "VEHICLE"),
        required=False,
    )
    entity_id = serializers.UUIDField(required=False)

    def validate(self, attrs):
        has_document = "document_id" in attrs
        has_entity_type = "entity_type" in attrs
        has_entity_id = "entity_id" in attrs
        has_dossier = has_entity_type and has_entity_id
        if has_entity_type != has_entity_id or has_document == has_dossier:
            raise serializers.ValidationError(
                {
                    "non_field_errors": [
                        "Fournissez document_id ou entity_type avec entity_id."
                    ]
                }
            )
        return attrs


class ReferenceQuerySerializer(StrictSerializer):
    reference_id = serializers.UUIDField(required=False)
    vehicle_id = serializers.UUIDField(required=False)
    driver_id = serializers.UUIDField(required=False)
    vehicle_token = serializers.CharField(max_length=4096, required=False, trim_whitespace=True)
    driver_token = serializers.CharField(max_length=4096, required=False, trim_whitespace=True)
    latitude = serializers.FloatField(min_value=-90, max_value=90, required=False)
    longitude = serializers.FloatField(min_value=-180, max_value=180, required=False)
    observed_at = serializers.DateTimeField(required=False)

    def validate(self, attrs):
        has_reference = "reference_id" in attrs
        has_tokens = "vehicle_token" in attrs or "driver_token" in attrs
        has_ids = "vehicle_id" in attrs or "driver_id" in attrs
        has_location = "latitude" in attrs or "longitude" in attrs
        if has_reference:
            if has_tokens or has_ids or has_location or "observed_at" in attrs:
                raise serializers.ValidationError(
                    {"non_field_errors": ["reference_id ne peut pas être combiné avec un scan."]}
                )
            return attrs
        if has_tokens and not (
            "vehicle_token" in attrs and "driver_token" in attrs
        ):
            raise serializers.ValidationError(
                {"non_field_errors": ["Les deux jetons QR sont requis."]}
            )
        if has_tokens and has_ids:
            raise serializers.ValidationError(
                {"non_field_errors": ["Utilisez les jetons QR ou les identifiants, pas les deux."]}
            )
        if not has_tokens and not has_ids:
            raise serializers.ValidationError(
                {"non_field_errors": ["Fournissez une référence ou un QR de contrôle."]}
            )
        if has_location and not (
            "latitude" in attrs and "longitude" in attrs
        ):
            raise serializers.ValidationError(
                {"non_field_errors": ["latitude et longitude sont requises ensemble."]}
            )
        return attrs


class MobilityQuerySerializer(DateRangeInputMixin, StrictSerializer):
    from_date = serializers.DateField(source="from")
    to_date = serializers.DateField(source="to")
    zone = serializers.CharField(required=False, allow_blank=False, max_length=120)

    def validate(self, attrs):
        start, end = attrs["from"], attrs["to"]
        if end < start:
            raise serializers.ValidationError(
                {"to": ["La date de fin doit être postérieure ou égale à la date de début."]}
            )
        if (end - start).days > 365:
            raise serializers.ValidationError(
                {"to": ["La période ne peut pas dépasser 366 jours."]}
            )
        return attrs


class QuotaSerializer(DateRangeInputMixin, StrictSerializer):
    proposed_quota = serializers.IntegerField(min_value=0, max_value=1_000_000)
    zone = serializers.CharField(required=False, allow_blank=False, max_length=120)
    from_date = serializers.DateField(source="from", required=False)
    to_date = serializers.DateField(source="to", required=False)

    def validate(self, attrs):
        has_from, has_to = "from" in attrs, "to" in attrs
        if has_from != has_to:
            raise serializers.ValidationError(
                {"non_field_errors": ["from et to doivent être fournis ensemble."]}
            )
        if has_from:
            start, end = attrs["from"], attrs["to"]
            if end < start:
                raise serializers.ValidationError(
                    {"to": ["La date de fin doit être postérieure ou égale à la date de début."]}
                )
            if (end - start).days > 365:
                raise serializers.ValidationError(
                    {"to": ["La période ne peut pas dépasser 366 jours."]}
                )
        return attrs


class ReportSerializer(DateRangeInputMixin, QuestionSerializer):
    from_date = serializers.DateField(source="from")
    to_date = serializers.DateField(source="to")

    def validate(self, attrs):
        start, end = attrs["from"], attrs["to"]
        if end < start:
            raise serializers.ValidationError(
                {"to": ["La date de fin doit être postérieure ou égale à la date de début."]}
            )
        if (end - start).days > 365:
            raise serializers.ValidationError(
                {"to": ["La période ne peut pas dépasser 366 jours."]}
            )
        return attrs


class ModelAnswerSerializer(StrictSerializer):
    answer = serializers.CharField(min_length=1, max_length=4000, trim_whitespace=True)
    limitations = serializers.ListField(
        child=serializers.CharField(max_length=280, trim_whitespace=True),
        max_length=8,
        required=False,
        default=list,
    )


class AgentRunSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentRun
        fields = (
            "id",
            "agent",
            "status",
            "answer",
            "sources",
            "limitations",
            "created_at",
        )
        read_only_fields = fields


class FraudAgentRunSerializer(AgentRunSerializer):
    severity = serializers.SerializerMethodField()
    findings = serializers.SerializerMethodField()

    class Meta(AgentRunSerializer.Meta):
        fields = (*AgentRunSerializer.Meta.fields, "severity", "findings")

    @extend_schema_field(
        serializers.ChoiceField(choices=("NONE", "LOW", "MEDIUM", "HIGH", "CRITICAL"))
    )
    def get_severity(self, obj):
        return obj.request_data.get("severity", "NONE")

    @extend_schema_field(serializers.ListField(child=serializers.DictField()))
    def get_findings(self, obj):
        return obj.request_data.get("findings", [])


class PaginatedAgentRunsSerializer(serializers.Serializer):
    count = serializers.IntegerField(min_value=0)
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = AgentRunSerializer(many=True)


