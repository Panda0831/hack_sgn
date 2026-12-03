import math

from django.conf import settings
from django.contrib.gis.geos import Point
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.control.models import Inspection, QRCode


class StrictInputMixin:
    """Refuse les champs non prévus au contrat."""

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
        "invalid": "Un point GeoJSON [longitude, latitude] est requis.",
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


class QRCodeSerializer(serializers.ModelSerializer):
    subject_id = serializers.SerializerMethodField()

    class Meta:
        model = QRCode
        fields = ("id", "subject_id", "subject_type", "token", "issued_at")
        read_only_fields = fields

    def get_subject_id(self, obj) -> str:
        return str(obj.vehicle_id or obj.driver_id)


class QRRevokeSerializer(StrictInputMixin, serializers.Serializer):
    reason = serializers.CharField(
        max_length=500, allow_blank=False, trim_whitespace=True
    )


class QRRevokeResponseSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    revoked_at = serializers.DateTimeField(read_only=True)


class QRVerifySerializer(StrictInputMixin, serializers.Serializer):
    vehicle_token = serializers.CharField(max_length=4096, trim_whitespace=True)
    driver_token = serializers.CharField(max_length=4096, trim_whitespace=True)


class VerifyResultSerializer(serializers.Serializer):
    result = serializers.ChoiceField(
        choices=("COMPLIANT", "NON_COMPLIANT", "UNKNOWN")
    )
    vehicle_id = serializers.UUIDField(allow_null=True)
    driver_id = serializers.UUIDField(allow_null=True)
    reason_codes = serializers.ListField(child=serializers.CharField())
    checked_at = serializers.DateTimeField()


class InspectionCreateSerializer(StrictInputMixin, serializers.Serializer):
    client_id = serializers.UUIDField()
    vehicle_token = serializers.CharField(max_length=4096, trim_whitespace=True)
    driver_token = serializers.CharField(max_length=4096, trim_whitespace=True)
    inspected_at = serializers.DateTimeField()
    location = GeoJSONPointField()


class InspectionSerializer(serializers.ModelSerializer):
    client_id = serializers.UUIDField(read_only=True)
    vehicle_id = serializers.UUIDField(read_only=True, allow_null=True)
    driver_id = serializers.UUIDField(read_only=True, allow_null=True)
    location = GeoJSONPointField(read_only=True)
    reason_codes = serializers.ListField(
        child=serializers.CharField(), read_only=True
    )

    class Meta:
        model = Inspection
        fields = (
            "id",
            "client_id",
            "vehicle_id",
            "driver_id",
            "inspected_at",
            "location",
            "result",
            "reason_codes",
        )
        read_only_fields = fields


class SyncVehicleSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    registration_number = serializers.CharField()
    type = serializers.CharField()
    owner_id = serializers.UUIDField()
    status = serializers.CharField()
    is_compliant = serializers.BooleanField(allow_null=True)


class SyncDriverSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    user_id = serializers.UUIDField()
    status = serializers.CharField()


class SyncAssignmentSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    vehicle_id = serializers.UUIDField()
    driver_id = serializers.UUIDField()
    starts_at = serializers.DateTimeField()
    ends_at = serializers.DateTimeField(allow_null=True)


class PublicKeySerializer(serializers.Serializer):
    kid = serializers.CharField()
    key = serializers.CharField()


class SyncPullSerializer(serializers.Serializer):
    snapshot_at = serializers.DateTimeField()
    vehicles = SyncVehicleSerializer(many=True)
    drivers = SyncDriverSerializer(many=True)
    assignments = SyncAssignmentSerializer(many=True)
    revoked_qr_ids = serializers.ListField(child=serializers.UUIDField())
    public_keys = PublicKeySerializer(many=True)
    max_age_seconds = serializers.IntegerField()


class SyncPushSerializer(StrictInputMixin, serializers.Serializer):
    items = serializers.ListField(
        child=serializers.DictField(),
        allow_empty=False,
        max_length=getattr(settings, "CONTROL_SYNC_MAX_ITEMS", 100),
    )


class SyncPushResultSerializer(serializers.Serializer):
    client_id = serializers.UUIDField(allow_null=True)
    status = serializers.ChoiceField(
        choices=("ACCEPTED", "DUPLICATE", "CONFLICT", "REJECTED")
    )
    inspection_id = serializers.UUIDField(allow_null=True)
    reason_code = serializers.CharField(allow_null=True)


class SyncPushResponseSerializer(serializers.Serializer):
    results = SyncPushResultSerializer(many=True)
