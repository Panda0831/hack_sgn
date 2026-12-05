import math

from django.contrib.gis.geos import Point
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.mobility.models import Shift, TrafficCount, TrafficDuration, TrafficLevel


class StrictInputMixin:
    """Reject payload keys that are not part of the public API contract."""

    def to_internal_value(self, data):
        if hasattr(data, "keys"):
            unknown = set(data.keys()) - set(self.fields)
            if unknown:
                raise serializers.ValidationError(
                    {field: ["Champ non autorisé."] for field in sorted(unknown)}
                )
        return super().to_internal_value(data)


@extend_schema_field(
    {
        "type": "object",
        "properties": {
            "type": {"type": "string", "enum": ["Point"]},
            "coordinates": {
                "type": "array",
                "items": {"type": "number"},
                "minItems": 2,
                "maxItems": 2,
            },
        },
        "required": ["type", "coordinates"],
    }
)
class GeoJSONPointField(serializers.Field):
    default_error_messages = {
        "invalid": "Un point GeoJSON [longitude, latitude] valide est requis.",
    }

    def to_internal_value(self, data):
        if not isinstance(data, dict) or data.get("type") != "Point":
            self.fail("invalid")
        coordinates = data.get("coordinates")
        if not isinstance(coordinates, (list, tuple)) or len(coordinates) != 2:
            self.fail("invalid")
        longitude, latitude = coordinates
        if isinstance(longitude, bool) or isinstance(latitude, bool):
            self.fail("invalid")
        try:
            longitude = float(longitude)
            latitude = float(latitude)
        except (TypeError, ValueError):
            self.fail("invalid")
        if not math.isfinite(longitude) or not math.isfinite(latitude):
            self.fail("invalid")
        if not -180 <= longitude <= 180 or not -90 <= latitude <= 90:
            self.fail("invalid")
        return Point(longitude, latitude, srid=4326)

    def to_representation(self, value):
        if value is None:
            return None
        return {"type": "Point", "coordinates": [value.x, value.y]}


class ShiftStartSerializer(StrictInputMixin, serializers.Serializer):
    assignment_id = serializers.UUIDField()
    started_at = serializers.DateTimeField()


class ShiftEndSerializer(StrictInputMixin, serializers.Serializer):
    shift_id = serializers.UUIDField()
    ended_at = serializers.DateTimeField()


class ShiftSerializer(serializers.ModelSerializer):
    assignment_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = Shift
        fields = (
            "id",
            "assignment_id",
            "started_at",
            "ended_at",
            "overlap_detected",
        )
        read_only_fields = fields


class TrafficCountCreateSerializer(StrictInputMixin, serializers.Serializer):
    started_at = serializers.DateTimeField()
    duration_minutes = serializers.ChoiceField(
        choices=TrafficDuration.choices, required=False
    )
    tuk_count = serializers.IntegerField(min_value=0, required=False)
    cyclo_count = serializers.IntegerField(min_value=0, required=False)
    traffic_level = serializers.ChoiceField(
        choices=TrafficLevel.choices, required=False
    )
    note = serializers.CharField(
        required=False,
        default="",
        max_length=280,
        allow_blank=True,
        trim_whitespace=True,
    )
    zone = serializers.CharField(
        required=False,
        default="",
        max_length=120,
        allow_blank=True,
        trim_whitespace=True,
    )
    location = GeoJSONPointField()

    def validate_zone(self, value):
        return value.casefold()

    def validate(self, attrs):
        count_fields = {"duration_minutes", "tuk_count", "cyclo_count"}
        if attrs.get("traffic_level"):
            conflicts = count_fields.intersection(attrs)
            if conflicts:
                raise serializers.ValidationError(
                    {field: ["Ne pas mélanger le niveau de trafic et un comptage."] for field in sorted(conflicts)}
                )
            return attrs

        missing = count_fields - attrs.keys()
        if missing:
            raise serializers.ValidationError(
                {field: ["Ce champ est requis pour un comptage chiffré."] for field in sorted(missing)}
            )
        return attrs


class TrafficCountSerializer(serializers.ModelSerializer):
    location = GeoJSONPointField(read_only=True)

    class Meta:
        model = TrafficCount
        fields = (
            "id",
            "started_at",
            "duration_minutes",
            "tuk_count",
            "cyclo_count",
            "traffic_level",
            "note",
            "zone",
            "location",
        )
        read_only_fields = fields
