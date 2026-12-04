from rest_framework import serializers

from apps.registry.models import (
    Assignment,
    Decision,
    Document,
    DocumentType,
    Driver,
    IssuedDocument,
    IssuedDocumentType,
    Owner,
    Vehicle,
    VehicleType,
)
from apps.registry.services import (
    UNSET,
    create_assignment,
    create_document,
    create_vehicle,
    get_compliance_status,
    issue_issued_document,
    register_driver,
    register_owner,
    revoke_issued_document,
    update_assignment,
    update_document,
    update_profile,
    update_vehicle,
)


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


class OwnerSerializer(serializers.ModelSerializer):
    user_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = Owner
        fields = ("id", "user_id", "status", "first_name", "last_name", "phone")
        read_only_fields = fields


class DriverSerializer(serializers.ModelSerializer):
    user_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = Driver
        fields = ("id", "user_id", "status", "first_name", "last_name", "phone")
        read_only_fields = fields


class VehicleSerializer(serializers.ModelSerializer):
    owner_id = serializers.UUIDField(read_only=True)
    is_compliant = serializers.SerializerMethodField()

    class Meta:
        model = Vehicle
        fields = (
            "id",
            "registration_number",
            "type",
            "owner_id",
            "status",
            "is_compliant",
        )
        read_only_fields = fields

    def get_is_compliant(self, obj) -> bool | None:
        return get_compliance_status(obj)


class DocumentSerializer(serializers.ModelSerializer):
    vehicle_id = serializers.UUIDField(read_only=True, allow_null=True)
    driver_id = serializers.UUIDField(read_only=True, allow_null=True)

    class Meta:
        model = Document
        fields = ("id", "vehicle_id", "driver_id", "type", "expires_on", "status")
        read_only_fields = fields


class AssignmentSerializer(serializers.ModelSerializer):
    vehicle_id = serializers.UUIDField(read_only=True)
    driver_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = Assignment
        fields = ("id", "vehicle_id", "driver_id", "starts_at", "ends_at")
        read_only_fields = fields


class OwnerCreateSerializer(StrictInputMixin, serializers.Serializer):
    def create(self, validated_data):
        return register_owner(user=self.context["request"].user)


class DriverCreateSerializer(StrictInputMixin, serializers.Serializer):
    def create(self, validated_data):
        return register_driver(user=self.context["request"].user)


class ProfileUpdateSerializer(StrictInputMixin, serializers.Serializer):
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    phone = serializers.RegexField(
        r"^\+?[0-9 ()-]{3,32}$", max_length=32, required=False, allow_blank=True
    )

    def update(self, instance, validated_data):
        return update_profile(actor=self.context["request"].user, profile=instance, **validated_data)


class VehicleCreateSerializer(StrictInputMixin, serializers.Serializer):
    registration_number = serializers.CharField(max_length=32, trim_whitespace=True)
    type = serializers.ChoiceField(choices=VehicleType)
    declared_zone = serializers.CharField(
        max_length=120,
        required=False,
        allow_blank=True,
        write_only=True,
        default="",
    )

    def create(self, validated_data):
        return create_vehicle(actor=self.context["request"].user, **validated_data)


class VehicleUpdateSerializer(StrictInputMixin, serializers.Serializer):
    registration_number = serializers.CharField(
        max_length=32, required=False, trim_whitespace=True
    )
    declared_zone = serializers.CharField(
        max_length=120, required=False, allow_blank=True, write_only=True
    )

    def update(self, instance, validated_data):
        return update_vehicle(
            actor=self.context["request"].user, vehicle=instance, **validated_data
        )


class DocumentCreateSerializer(StrictInputMixin, serializers.Serializer):
    vehicle_id = serializers.UUIDField(required=False, allow_null=True)
    driver_id = serializers.UUIDField(required=False, allow_null=True)
    type = serializers.ChoiceField(choices=DocumentType)
    expires_on = serializers.DateField()
    file = serializers.FileField()

    def validate(self, attrs):
        vehicle_id = attrs.get("vehicle_id")
        driver_id = attrs.get("driver_id")
        if (vehicle_id is None) == (driver_id is None):
            raise serializers.ValidationError(
                {"target": ["Indiquer un véhicule ou un chauffeur, pas les deux."]}
            )
        return attrs

    def create(self, validated_data):
        return create_document(actor=self.context["request"].user, **validated_data)


class DocumentUpdateSerializer(StrictInputMixin, serializers.Serializer):
    expires_on = serializers.DateField(required=False)
    file = serializers.FileField(required=False)

    def update(self, instance, validated_data):
        return update_document(
            actor=self.context["request"].user, document=instance, **validated_data
        )


class AssignmentCreateSerializer(StrictInputMixin, serializers.Serializer):
    vehicle_id = serializers.UUIDField()
    driver_id = serializers.UUIDField()
    starts_at = serializers.DateTimeField()
    ends_at = serializers.DateTimeField(required=False, allow_null=True, default=None)

    def validate(self, attrs):
        if attrs.get("ends_at") is not None and attrs["ends_at"] <= attrs["starts_at"]:
            raise serializers.ValidationError(
                {"ends_at": ["La fin doit suivre le début."]}
            )
        return attrs

    def create(self, validated_data):
        return create_assignment(actor=self.context["request"].user, **validated_data)


class AssignmentUpdateSerializer(StrictInputMixin, serializers.Serializer):
    starts_at = serializers.DateTimeField(required=False)
    ends_at = serializers.DateTimeField(required=False, allow_null=True)

    def validate(self, attrs):
        if (
            "ends_at" in attrs
            and attrs["ends_at"] is not None
            and "starts_at" in attrs
            and attrs["ends_at"] <= attrs["starts_at"]
        ):
            raise serializers.ValidationError(
                {"ends_at": ["La fin doit suivre le début."]}
            )
        return attrs

    def update(self, instance, validated_data):
        ends_at = validated_data.pop("ends_at", UNSET)
        return update_assignment(
            actor=self.context["request"].user,
            assignment=instance,
            ends_at=ends_at,
            **validated_data,
        )


class ValidationSerializer(StrictInputMixin, serializers.Serializer):
    decision = serializers.ChoiceField(choices=Decision)
    reason = serializers.CharField(
        max_length=500, required=False, allow_blank=True, default=""
    )

    def validate(self, attrs):
        if attrs["decision"] == Decision.REJECT and not attrs["reason"].strip():
            raise serializers.ValidationError(
                {"reason": ["Un motif est obligatoire en cas de refus."]}
            )
        return attrs


class IssuedDocumentSerializer(serializers.ModelSerializer):
    driver_id = serializers.UUIDField(read_only=True, allow_null=True)
    vehicle_id = serializers.UUIDField(read_only=True, allow_null=True)
    status = serializers.CharField(source="effective_status", read_only=True)
    is_valid = serializers.BooleanField(read_only=True)
    download_available = serializers.SerializerMethodField()

    class Meta:
        model = IssuedDocument
        fields = (
            "id",
            "reference_number",
            "document_type",
            "driver_id",
            "vehicle_id",
            "status",
            "approved_at",
            "issued_at",
            "expires_at",
            "template_version",
            "is_demo",
            "is_valid",
            "download_available",
        )
        read_only_fields = fields

    def get_download_available(self, obj) -> bool:
        return bool(obj.pdf_file.name)


class IssueIssuedDocumentSerializer(StrictInputMixin, serializers.Serializer):
    document_type = serializers.ChoiceField(choices=IssuedDocumentType)
    driver_id = serializers.UUIDField(required=False)
    vehicle_id = serializers.UUIDField(required=False)

    def validate(self, attrs):
        document_type = attrs["document_type"]
        if document_type == IssuedDocumentType.CAPACITY_CERTIFICATE:
            if "driver_id" not in attrs or "vehicle_id" in attrs:
                raise serializers.ValidationError(
                    {"target": ["Indiquer uniquement driver_id pour ce document."]}
                )
        elif "vehicle_id" not in attrs or "driver_id" in attrs:
            raise serializers.ValidationError(
                {"target": ["Indiquer uniquement vehicle_id pour ce document."]}
            )
        return attrs

    def create(self, validated_data):
        return issue_issued_document(
            actor=self.context["request"].user,
            idempotency_key=self.context["idempotency_key"],
            **validated_data,
        )


class RevokeIssuedDocumentSerializer(StrictInputMixin, serializers.Serializer):
    reason = serializers.CharField(min_length=1, max_length=500, trim_whitespace=True)

    def create(self, validated_data):
        return revoke_issued_document(
            actor=self.context["request"].user,
            document_id=self.context["document_id"],
            **validated_data,
        )


class VerifyIssuedDocumentSerializer(serializers.Serializer):
    reference_number = serializers.CharField()
    document_type = serializers.ChoiceField(choices=IssuedDocumentType)
    valid = serializers.BooleanField()
    status = serializers.CharField()
    expires_at = serializers.DateTimeField(allow_null=True)
    is_demo = serializers.BooleanField()
