from rest_framework import serializers

from apps.accounts.models import UserRole
from apps.accounts.selectors import get_user_role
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
    create_municipal_profile,
    create_vehicle,
    get_compliance_status,
    get_driver_compliance_reasons,
    get_vehicle_compliance_reasons,
    issue_issued_document,
    renew_issued_document,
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


class RegistryHistoryEntrySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    decision = serializers.CharField()
    reason = serializers.CharField()
    actor_id = serializers.UUIDField()
    created_at = serializers.DateTimeField()


class OwnerSerializer(serializers.ModelSerializer):
    user_id = serializers.UUIDField(read_only=True, allow_null=True)
    photo_available = serializers.SerializerMethodField()

    class Meta:
        model = Owner
        fields = (
            "id", "user_id", "status", "first_name", "last_name", "phone",
            "cin", "address", "photo_available",
        )
        read_only_fields = fields

    def get_photo_available(self, obj) -> bool:
        return bool(obj.photo.name)


class DriverSerializer(serializers.ModelSerializer):
    user_id = serializers.UUIDField(read_only=True, allow_null=True)
    photo_available = serializers.SerializerMethodField()
    is_compliant = serializers.SerializerMethodField()
    compliance_reasons = serializers.SerializerMethodField()

    class Meta:
        model = Driver
        fields = (
            "id", "user_id", "status", "first_name", "last_name", "phone",
            "cin", "address", "photo_available", "is_compliant", "compliance_reasons",
        )
        read_only_fields = fields

    def get_photo_available(self, obj) -> bool:
        return bool(obj.photo.name)

    def get_is_compliant(self, obj) -> bool:
        return not get_driver_compliance_reasons(obj)

    def get_compliance_reasons(self, obj) -> list[str]:
        return get_driver_compliance_reasons(obj)


class VehicleSerializer(serializers.ModelSerializer):
    owner_id = serializers.UUIDField(read_only=True)
    is_compliant = serializers.SerializerMethodField()
    compliance_reasons = serializers.SerializerMethodField()
    photo_available = serializers.SerializerMethodField()

    class Meta:
        model = Vehicle
        fields = (
            "id",
            "registration_number",
            "type",
            "owner_id",
            "declared_zone",
            "status",
            "is_compliant",
            "compliance_reasons",
            "photo_available",
        )
        read_only_fields = fields

    def get_is_compliant(self, obj) -> bool | None:
        return get_compliance_status(obj)

    def get_photo_available(self, obj) -> bool:
        return bool(obj.photo.name)

    def get_compliance_reasons(self, obj) -> list[str]:
        return get_vehicle_compliance_reasons(obj)


class DocumentSerializer(serializers.ModelSerializer):
    owner_id = serializers.UUIDField(read_only=True, allow_null=True)
    vehicle_id = serializers.UUIDField(read_only=True, allow_null=True)
    driver_id = serializers.UUIDField(read_only=True, allow_null=True)

    class Meta:
        model = Document
        fields = ("id", "owner_id", "vehicle_id", "driver_id", "type", "expires_on", "status")
        read_only_fields = fields


class AssignmentSerializer(serializers.ModelSerializer):
    vehicle_id = serializers.UUIDField(read_only=True)
    driver_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = Assignment
        fields = ("id", "vehicle_id", "driver_id", "starts_at", "ends_at")
        read_only_fields = fields


class ProfileCreateSerializer(StrictInputMixin, serializers.Serializer):
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    cin = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    address = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    phone = serializers.RegexField(
        r"^\+?[0-9 ()-]{3,32}$", max_length=32, required=False, allow_blank=True, default=""
    )
    photo = serializers.FileField(required=False)
    user_id = serializers.UUIDField(required=False)
    profile_type = None

    def validate(self, attrs):
        if get_user_role(self.context["request"].user) in (
            UserRole.MUNICIPAL_AGENT,
            UserRole.ADMIN,
        ):
            required = ("first_name", "last_name", "cin", "address", "phone", "photo")
            missing = [field for field in required if field not in attrs or not attrs[field]]
            if missing:
                raise serializers.ValidationError(
                    {field: ["Ce champ est obligatoire pour une création municipale."] for field in missing}
                )
        return attrs

    def create(self, validated_data):
        return create_municipal_profile(
            actor=self.context["request"].user,
            profile_type=self.profile_type,
            **validated_data,
        )


class OwnerCreateSerializer(ProfileCreateSerializer):
    profile_type = "OWNER"


class DriverCreateSerializer(ProfileCreateSerializer):
    profile_type = "DRIVER"


class ProfileUpdateSerializer(StrictInputMixin, serializers.Serializer):
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    phone = serializers.RegexField(
        r"^\+?[0-9 ()-]{3,32}$", max_length=32, required=False, allow_blank=True
    )
    cin = serializers.CharField(max_length=32, required=False)
    address = serializers.CharField(max_length=255, required=False)
    photo = serializers.FileField(required=False)

    def update(self, instance, validated_data):
        return update_profile(actor=self.context["request"].user, profile=instance, **validated_data)


class VehicleCreateSerializer(StrictInputMixin, serializers.Serializer):
    registration_number = serializers.CharField(max_length=32, trim_whitespace=True)
    type = serializers.ChoiceField(choices=VehicleType)
    owner_id = serializers.UUIDField(required=False)
    photo = serializers.FileField(required=False)
    declared_zone = serializers.CharField(
        max_length=120,
        required=False,
        allow_blank=True,
        write_only=True,
        default="",
    )

    def create(self, validated_data):
        return create_vehicle(actor=self.context["request"].user, **validated_data)

    def validate(self, attrs):
        if (
            get_user_role(self.context["request"].user)
            in (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN)
            and "owner_id" not in attrs
        ):
            raise serializers.ValidationError({"owner_id": ["Ce champ est obligatoire."]})
        return attrs


class VehicleUpdateSerializer(StrictInputMixin, serializers.Serializer):
    registration_number = serializers.CharField(
        max_length=32, required=False, trim_whitespace=True
    )
    declared_zone = serializers.CharField(
        max_length=120, required=False, allow_blank=True, write_only=True
    )
    owner_id = serializers.UUIDField(required=False)
    type = serializers.ChoiceField(choices=VehicleType, required=False)
    photo = serializers.FileField(required=False)

    def update(self, instance, validated_data):
        return update_vehicle(
            actor=self.context["request"].user, vehicle=instance, **validated_data
        )


class DocumentCreateSerializer(StrictInputMixin, serializers.Serializer):
    vehicle_id = serializers.UUIDField(required=False, allow_null=True)
    driver_id = serializers.UUIDField(required=False, allow_null=True)
    owner_id = serializers.UUIDField(required=False, allow_null=True)
    type = serializers.ChoiceField(choices=DocumentType)
    expires_on = serializers.DateField()
    file = serializers.FileField()

    def validate(self, attrs):
        targets = [attrs.get(field) for field in ("owner_id", "vehicle_id", "driver_id")]
        if sum(value is not None for value in targets) != 1:
            raise serializers.ValidationError(
                {"target": ["Indiquer exactement un propriétaire, véhicule ou chauffeur."]}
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


class DeactivationSerializer(StrictInputMixin, serializers.Serializer):
    reason = serializers.CharField(min_length=1, max_length=500, trim_whitespace=True)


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


class RenewIssuedDocumentSerializer(StrictInputMixin, serializers.Serializer):
    def create(self, validated_data):
        return renew_issued_document(
            actor=self.context["request"].user,
            document_id=self.context["document_id"],
            idempotency_key=self.context["idempotency_key"],
        )


class VerifyIssuedDocumentSerializer(serializers.Serializer):
    reference_number = serializers.CharField()
    document_type = serializers.ChoiceField(choices=IssuedDocumentType)
    valid = serializers.BooleanField()
    status = serializers.CharField()
    expires_at = serializers.DateTimeField(allow_null=True)
    is_demo = serializers.BooleanField()
