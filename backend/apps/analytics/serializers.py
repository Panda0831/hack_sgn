from rest_framework import serializers


class StrictInputMixin:
    def to_internal_value(self, data):
        if hasattr(data, "keys"):
            unknown = set(data.keys()) - set(self.fields)
            if unknown:
                raise serializers.ValidationError(
                    {field: ["Champ non autorisé."] for field in sorted(unknown)}
                )
        return super().to_internal_value(data)


class DateRangeQuerySerializer(serializers.Serializer):
    def get_fields(self):
        return {
            "from": serializers.DateField(),
            "to": serializers.DateField(),
        }

    def to_internal_value(self, data):
        unknown = set(data.keys()) - set(self.fields)
        if unknown:
            raise serializers.ValidationError(
                {field: ["Paramètre non autorisé."] for field in sorted(unknown)}
            )
        return super().to_internal_value(data)

    def validate(self, attrs):
        if attrs["to"] < attrs["from"]:
            raise serializers.ValidationError(
                {"to": ["La date de fin doit être postérieure ou égale à la date de début."]}
            )
        return attrs


class OverviewQuerySerializer(DateRangeQuerySerializer):
    def get_fields(self):
        fields = super().get_fields()
        fields["zone"] = serializers.CharField(
            required=False,
            max_length=120,
            allow_blank=False,
            trim_whitespace=True,
        )
        return fields


class HeatmapQuerySerializer(DateRangeQuerySerializer):
    def get_fields(self):
        fields = super().get_fields()
        fields["source"] = serializers.ChoiceField(
            choices=("inspections", "traffic_counts")
        )
        fields["zone"] = serializers.CharField(
            required=False,
            max_length=120,
            allow_blank=False,
            trim_whitespace=True,
        )
        return fields


class AnomaliesQuerySerializer(DateRangeQuerySerializer):
    def get_fields(self):
        fields = super().get_fields()
        fields["page"] = serializers.IntegerField(required=False, min_value=1)
        return fields


class TrafficQuerySerializer(OverviewQuerySerializer):
    pass


class SimulationSerializer(StrictInputMixin, serializers.Serializer):
    proposed_quota = serializers.IntegerField(min_value=0)
    zone = serializers.CharField(
        required=False,
        max_length=120,
        allow_blank=False,
        trim_whitespace=True,
    )


class PeriodSerializer(serializers.Serializer):
    def get_fields(self):
        return {
            "from": serializers.DateField(),
            "to": serializers.DateField(),
        }


class AnalyticsSummarySerializer(serializers.Serializer):
    period = PeriodSerializer()
    limitations = serializers.ListField(child=serializers.CharField())
    active_vehicles = serializers.IntegerField(min_value=0)
    compliant = serializers.IntegerField(min_value=0)
    non_compliant = serializers.IntegerField(min_value=0)
    unknown = serializers.IntegerField(min_value=0)


class GeoJSONPointSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=("Point",))
    coordinates = serializers.ListField(
        child=serializers.FloatField(),
        min_length=2,
        max_length=2,
    )


class HeatmapPropertiesSerializer(serializers.Serializer):
    count = serializers.IntegerField(min_value=0)
    tuk_tuk = serializers.IntegerField(min_value=0)
    cyclo_pousse = serializers.IntegerField(min_value=0)
    unknown = serializers.IntegerField(min_value=0)


class GeoJSONFeatureSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=("Feature",))
    geometry = GeoJSONPointSerializer()
    properties = HeatmapPropertiesSerializer()


class GeoJSONFeatureCollectionSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=("FeatureCollection",))
    features = GeoJSONFeatureSerializer(many=True)


class HeatmapSerializer(serializers.Serializer):
    period = PeriodSerializer()
    limitations = serializers.ListField(child=serializers.CharField())
    source = serializers.ChoiceField(choices=("inspections", "traffic_counts"))
    features = GeoJSONFeatureCollectionSerializer()


class AnomalySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    type = serializers.CharField()
    reference_id = serializers.UUIDField()
    status = serializers.ChoiceField(choices=("SUSPECTED",))


class PaginatedAnomaliesSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.CharField(allow_null=True)
    previous = serializers.CharField(allow_null=True)
    results = AnomalySerializer(many=True)


class TrafficSummarySerializer(serializers.Serializer):
    period = PeriodSerializer()
    limitations = serializers.ListField(child=serializers.CharField())
    observations = serializers.IntegerField(min_value=0)
    legacy_observations = serializers.IntegerField(min_value=0)
    tuk_count = serializers.IntegerField(min_value=0)
    cyclo_count = serializers.IntegerField(min_value=0)
    observed_minutes = serializers.IntegerField(min_value=0)
    traffic_levels = serializers.DictField(
        child=serializers.IntegerField(min_value=0)
    )


class SimulationResponseSerializer(serializers.Serializer):
    zone = serializers.CharField(required=False, allow_null=True)
    current_active = serializers.IntegerField(min_value=0)
    proposed_quota = serializers.IntegerField(min_value=0)
    difference = serializers.IntegerField()
    limitations = serializers.ListField(child=serializers.CharField())


class DriversQuerySerializer(OverviewQuerySerializer):
    pass


class InspectionFrequencyQuerySerializer(OverviewQuerySerializer):
    pass


class InspectionFrequencyZoneSerializer(serializers.Serializer):
    zone = serializers.CharField()
    tuk_tuk_count = serializers.IntegerField(min_value=0)
    cyclo_count = serializers.IntegerField(min_value=0)
    unidentified_count = serializers.IntegerField(min_value=0)
    total = serializers.IntegerField(min_value=0)


class InspectionFrequencySerializer(serializers.Serializer):
    period = PeriodSerializer()
    limitations = serializers.ListField(child=serializers.CharField())
    zones = InspectionFrequencyZoneSerializer(many=True)


class DriversSummarySerializer(serializers.Serializer):
    period = PeriodSerializer()
    limitations = serializers.ListField(child=serializers.CharField())
    active_drivers = serializers.IntegerField(min_value=0)
    assigned_drivers = serializers.IntegerField(min_value=0)
    compliant = serializers.IntegerField(min_value=0)
    non_compliant = serializers.IntegerField(min_value=0)
    unknown = serializers.IntegerField(min_value=0)
