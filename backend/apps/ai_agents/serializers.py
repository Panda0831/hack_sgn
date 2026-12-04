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
    document_id = serializers.UUIDField()


class ReferenceQuerySerializer(StrictSerializer):
    reference_id = serializers.UUIDField()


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


class QuotaSerializer(StrictSerializer):
    proposed_quota = serializers.IntegerField(min_value=0, max_value=1_000_000)
    zone = serializers.CharField(required=False, allow_blank=False, max_length=120)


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


class PaginatedAgentRunsSerializer(serializers.Serializer):
    count = serializers.IntegerField(min_value=0)
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = AgentRunSerializer(many=True)


