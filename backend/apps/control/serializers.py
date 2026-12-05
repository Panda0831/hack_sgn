import math

from django.conf import settings
from django.contrib.gis.geos import Point
from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.selectors import get_user_role
from apps.control.models import (
    AuthorityReport,
    AuthorityReportDecision,
    AuthorityReportEvidence,
    Inspection,
    QRCode,
    ReportReason,
    ReportTargetType,
)
from apps.control.selectors import MUNICIPAL_ROLES
from apps.control.services import (
    add_authority_report_evidence,
    create_authority_report,
    decide_authority_report,
    take_authority_report,
)
from apps.registry.storage import validate_upload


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


class AuthorityReportSerializer(serializers.ModelSerializer):
    client_id = serializers.UUIDField(read_only=True)
    reporter_id = serializers.UUIDField(read_only=True)
    target_id = serializers.SerializerMethodField()
    inspection_id = serializers.UUIDField(read_only=True, allow_null=True)
    location = GeoJSONPointField(read_only=True)
    assigned_to_id = serializers.UUIDField(read_only=True, allow_null=True)
    decided_by_id = serializers.UUIDField(read_only=True, allow_null=True)
    evidence_count = serializers.SerializerMethodField()
    fraud_analysis = serializers.JSONField(read_only=True)
    context_vehicle_id = serializers.UUIDField(read_only=True, allow_null=True)
    context_driver_id = serializers.UUIDField(read_only=True, allow_null=True)
    contact_details = serializers.SerializerMethodField()

    class Meta:
        model = AuthorityReport
        fields = (
            "id",
            "client_id",
            "reporter_id",
            "target_type",
            "target_id",
            "inspection_id",
            "context_vehicle_id",
            "context_driver_id",
            "observed_at",
            "reason_code",
            "description",
            "location",
            "fraud_analysis_status",
            "fraud_severity",
            "fraud_analysis",
            "contact_details",
            "status",
            "assigned_to_id",
            "decision",
            "decision_reason",
            "decided_by_id",
            "decided_at",
            "evidence_count",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_target_id(self, obj) -> str:
        return str(
            obj.vehicle_id
            or obj.driver_id
            or obj.owner_id
            or obj.document_id
            or obj.assignment_id
        )

    def get_evidence_count(self, obj) -> int:
        return obj.evidence.count()

    @extend_schema_field(
        {
            "type": "object",
            "nullable": True,
            "properties": {
                "driver": {
                    "type": "object",
                    "nullable": True,
                    "properties": {
                        "name": {"type": "string"},
                        "phone": {"type": "string"},
                    },
                },
                "owner": {
                    "type": "object",
                    "nullable": True,
                    "properties": {
                        "name": {"type": "string"},
                        "phone": {"type": "string"},
                    },
                },
            },
        }
    )
    def get_contact_details(self, obj):
        request = self.context.get("request")
        if request is None or get_user_role(request.user) not in MUNICIPAL_ROLES:
            return None

        vehicle = obj.context_vehicle or obj.vehicle
        driver = obj.context_driver or obj.driver
        if obj.inspection_id:
            vehicle = vehicle or obj.inspection.vehicle
            driver = driver or obj.inspection.driver
        if obj.assignment_id:
            vehicle = vehicle or obj.assignment.vehicle
            driver = driver or obj.assignment.driver
        if obj.document_id:
            vehicle = vehicle or obj.document.vehicle
            driver = driver or obj.document.driver
        document_owner = obj.document.owner if obj.document_id else None
        owner = obj.owner or document_owner or (vehicle.owner if vehicle else None)

        def contact(profile):
            if profile is None or not profile.phone:
                return None
            return {
                "name": " ".join(
                    part
                    for part in (profile.first_name.strip(), profile.last_name.strip())
                    if part
                ),
                "phone": profile.phone,
            }

        return {
            "driver": contact(driver),
            "owner": contact(owner),
        }

class AuthorityReportCreateSerializer(StrictInputMixin, serializers.Serializer):
    client_id = serializers.UUIDField()
    target_type = serializers.ChoiceField(choices=ReportTargetType)
    target_id = serializers.UUIDField()
    reason_code = serializers.ChoiceField(choices=ReportReason)
    description = serializers.CharField(max_length=2000, trim_whitespace=True)
    location = GeoJSONPointField()
    inspection_id = serializers.UUIDField(required=False, allow_null=True)
    context_vehicle_id = serializers.UUIDField(required=False, allow_null=True)
    context_driver_id = serializers.UUIDField(required=False, allow_null=True)
    observed_at = serializers.DateTimeField(required=False)
    fraud_run_id = serializers.UUIDField(required=False, allow_null=True)

    def create(self, validated_data):
        return create_authority_report(
            actor=(
                self.context["request"].user
                if "request" in self.context
                else self.context["actor"]
            ),
            **validated_data,
        )


class AuthorityReportEvidenceUploadSerializer(
    StrictInputMixin, serializers.Serializer
):
    files = serializers.ListField(
        child=serializers.FileField(),
        allow_empty=False,
        max_length=3,
    )

    def validate_files(self, files):
        for upload in files:
            try:
                validate_upload(upload)
            except DjangoValidationError as error:
                raise serializers.ValidationError(error.messages) from error
        return files

    def create(self, validated_data):
        return add_authority_report_evidence(
            actor=self.context["request"].user,
            report_id=self.context["report_id"],
            **validated_data,
        )


class AuthorityReportEvidenceMetadataSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuthorityReportEvidence
        fields = ("id", "created_at")
        read_only_fields = fields


class AuthorityReportTakeSerializer(StrictInputMixin, serializers.Serializer):
    def create(self, validated_data):
        return take_authority_report(
            actor=self.context["request"].user,
            report_id=self.context["report_id"],
        )


class AuthorityReportDecisionSerializer(StrictInputMixin, serializers.Serializer):
    decision = serializers.ChoiceField(choices=AuthorityReportDecision)
    reason = serializers.CharField(max_length=1000, trim_whitespace=True)

    def create(self, validated_data):
        return decide_authority_report(
            actor=self.context["request"].user,
            report_id=self.context["report_id"],
            **validated_data,
        )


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
        required=False,
        default=list,
        allow_empty=True,
        max_length=getattr(settings, "CONTROL_SYNC_MAX_ITEMS", 100),
    )
    reports = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        default=list,
        allow_empty=True,
        max_length=getattr(settings, "CONTROL_SYNC_MAX_ITEMS", 100),
    )

    def validate(self, attrs):
        if not attrs["items"] and not attrs["reports"]:
            raise serializers.ValidationError(
                {"items": ["Au moins une inspection ou un signalement est requis."]}
            )
        if len(attrs["items"]) + len(attrs["reports"]) > getattr(
            settings, "CONTROL_SYNC_MAX_ITEMS", 100
        ):
            raise serializers.ValidationError(
                {"items": ["Le nombre total d’éléments dépasse la limite de synchronisation."]}
            )
        return attrs


class SyncPushResultSerializer(serializers.Serializer):
    client_id = serializers.UUIDField(allow_null=True)
    status = serializers.ChoiceField(
        choices=("ACCEPTED", "DUPLICATE", "CONFLICT", "REJECTED")
    )
    inspection_id = serializers.UUIDField(allow_null=True)
    reason_code = serializers.CharField(allow_null=True)


class SyncPushReportResultSerializer(serializers.Serializer):
    client_id = serializers.UUIDField(allow_null=True)
    status = serializers.ChoiceField(
        choices=("ACCEPTED", "DUPLICATE", "CONFLICT", "REJECTED")
    )
    report_id = serializers.UUIDField(allow_null=True)
    reason_code = serializers.CharField(allow_null=True)


class SyncPushResponseSerializer(serializers.Serializer):
    results = SyncPushResultSerializer(many=True)
    report_results = SyncPushReportResultSerializer(many=True)
