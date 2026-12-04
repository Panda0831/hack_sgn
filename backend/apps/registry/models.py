import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower, Upper
from django.utils import timezone

from apps.registry.storage import (
    document_upload_to,
    issued_document_upload_to,
    photo_upload_to,
    private_storage,
)


class Status(models.TextChoices):
    PENDING = "PENDING", "En attente"
    ACTIVE = "ACTIVE", "Actif"
    REJECTED = "REJECTED", "Rejeté"
    SUSPENDED = "SUSPENDED", "Suspendu"


class VehicleType(models.TextChoices):
    TUK_TUK = "TUK_TUK", "Tuk-tuk"
    CYCLO_POUSSE = "CYCLO_POUSSE", "Cyclo-pousse"


class DocumentType(models.TextChoices):
    IDENTITY_CARD = "IDENTITY_CARD", "Pièce d’identité"
    PATENTE = "PATENTE", "Patente"
    PURPLE_CARD = "PURPLE_CARD", "Carte violette"
    INSPECTION = "INSPECTION", "Visite technique"
    CONFORMITY = "CONFORMITY", "Certificat de conformité"
    INSURANCE = "INSURANCE", "Assurance"
    REGISTRATION_CARD = "REGISTRATION_CARD", "Carte grise"
    VIGNETTE = "VIGNETTE", "Vignette"
    DRIVER_LICENSE = "DRIVER_LICENSE", "Permis de conduire"
    PROVISIONAL_LICENSE_1 = "PROVISIONAL_LICENSE_1", "Permis provisoire 1"
    PROVISIONAL_LICENSE_2 = "PROVISIONAL_LICENSE_2", "Permis provisoire 2"
    CAPACITY_CERTIFICATE = "CAPACITY_CERTIFICATE", "Certificat de capacité"
    OPERATING_AUTHORIZATION = "OPERATING_AUTHORIZATION", "Autorisation d’exploitation"
    OPERATING_PERMIT = "OPERATING_PERMIT", "Autorisation d’exploitation (legacy)"
    OTHER = "OTHER", "Autre"


class IssuedDocumentType(models.TextChoices):
    CAPACITY_CERTIFICATE = "CAPACITY_CERTIFICATE", "Certificat de capacité"
    OPERATING_AUTHORIZATION = "OPERATING_AUTHORIZATION", "Autorisation d’exploitation"


class IssuedDocumentStatus(models.TextChoices):
    PENDING_GENERATION = "PENDING_GENERATION", "En attente de génération"
    ISSUED = "ISSUED", "Généré"
    GENERATION_FAILED = "GENERATION_FAILED", "Échec de génération"
    REVOKED = "REVOKED", "Révoqué"


class IssuedDocumentAction(models.TextChoices):
    APPROVED = "APPROVED", "Décision de délivrance"
    RETRY = "RETRY", "Reprise de génération"
    REVOKED = "REVOKED", "Révoqué"


class Decision(models.TextChoices):
    APPROVE = "APPROVE", "Approuver"
    REJECT = "REJECT", "Rejeter"
    DEACTIVATE = "DEACTIVATE", "Désactiver"


class TimestampedModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
        ordering = ("-created_at", "id")


class CertificateTemplate(TimestampedModel):
    document_type = models.CharField(max_length=32, choices=IssuedDocumentType)
    version = models.CharField(max_length=32)
    validity_days = models.PositiveSmallIntegerField()
    is_approved = models.BooleanField(default=False)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="approved_certificate_templates",
        null=True,
        blank=True,
    )
    is_active = models.BooleanField(default=True)

    class Meta(TimestampedModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=("document_type", "version"),
                name="registry_template_type_version_uniq",
            ),
            models.UniqueConstraint(
                fields=("document_type",),
                condition=Q(is_approved=True, is_active=True),
                name="registry_template_active_type_uniq",
            ),
            models.CheckConstraint(
                condition=Q(validity_days__gt=0),
                name="registry_template_validity_positive",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        is_approved=False,
                        approved_at__isnull=True,
                        approved_by__isnull=True,
                    )
                    | Q(
                        is_approved=True,
                        approved_at__isnull=False,
                        approved_by__isnull=False,
                    )
                ),
                name="registry_template_approval_complete",
            ),
        ]
        indexes = [
            models.Index(
                fields=("document_type", "is_active"),
                name="registry_template_active_idx",
            ),
        ]


class IssuedDocumentSequence(models.Model):
    document_type = models.CharField(max_length=32, choices=IssuedDocumentType)
    year = models.PositiveSmallIntegerField()
    last_number = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("document_type", "year"),
                name="registry_issued_sequence_year_uniq",
            ),
        ]


class PersonProfile(TimestampedModel):
    first_name = models.CharField(max_length=150, blank=True, default="")
    last_name = models.CharField(max_length=150, blank=True, default="")
    phone = models.CharField(max_length=32, blank=True, default="")
    cin = models.CharField(max_length=32, blank=True, default="")
    address = models.CharField(max_length=255, blank=True, default="")
    photo = models.FileField(
        upload_to=photo_upload_to,
        storage=private_storage,
        blank=True,
        default="",
    )

    class Meta(TimestampedModel.Meta):
        abstract = True


class Owner(PersonProfile):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="owner_profile",
        null=True,
        blank=True,
    )
    status = models.CharField(max_length=16, choices=Status, default=Status.PENDING)

    class Meta(TimestampedModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=Status.values),
                name="registry_owner_status_valid",
            ),
            models.UniqueConstraint(
                Upper("cin"), condition=~Q(cin=""), name="registry_owner_cin_unique"
            ),
        ]
        indexes = [models.Index(fields=["status"], name="registry_owner_status_idx")]


class Driver(PersonProfile):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="driver_profile",
        null=True,
        blank=True,
    )
    status = models.CharField(max_length=16, choices=Status, default=Status.PENDING)

    class Meta(TimestampedModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=Status.values),
                name="registry_driver_status_valid",
            ),
            models.UniqueConstraint(
                Upper("cin"), condition=~Q(cin=""), name="registry_driver_cin_unique"
            ),
        ]
        indexes = [models.Index(fields=["status"], name="registry_driver_status_idx")]


class Vehicle(TimestampedModel):
    owner = models.ForeignKey(Owner, on_delete=models.PROTECT, related_name="vehicles")
    registration_number = models.CharField(max_length=32)
    type = models.CharField(max_length=16, choices=VehicleType)
    declared_zone = models.CharField(max_length=120, blank=True, default="")
    photo = models.FileField(
        upload_to=photo_upload_to,
        storage=private_storage,
        blank=True,
        default="",
    )
    status = models.CharField(max_length=16, choices=Status, default=Status.PENDING)

    class Meta(TimestampedModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=Q(type__in=VehicleType.values),
                name="registry_vehicle_type_valid",
            ),
            models.CheckConstraint(
                condition=Q(status__in=Status.values),
                name="registry_vehicle_status_valid",
            ),
            models.CheckConstraint(
                condition=~Q(registration_number=""),
                name="registry_vehicle_plate_present",
            ),
            models.UniqueConstraint(
                models.Func(
                    Upper("registration_number"), models.Value("[^A-Z0-9]"),
                    models.Value(""), models.Value("g"),
                    function="REGEXP_REPLACE", output_field=models.CharField(),
                ),
                name="registry_vehicle_plate_normalized_unique",
            ),
            models.UniqueConstraint(
                Lower("registration_number"),
                name="registry_vehicle_plate_ci_unique",
            ),
        ]
        indexes = [
            models.Index(fields=["owner", "status"], name="registry_vehicle_owner_idx"),
            models.Index(fields=["status"], name="registry_vehicle_status_idx"),
        ]


class Document(TimestampedModel):
    owner = models.ForeignKey(
        Owner,
        on_delete=models.PROTECT,
        related_name="documents",
        null=True,
        blank=True,
    )
    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.PROTECT,
        related_name="documents",
        null=True,
        blank=True,
    )
    driver = models.ForeignKey(
        Driver,
        on_delete=models.PROTECT,
        related_name="documents",
        null=True,
        blank=True,
    )
    type = models.CharField(max_length=32, choices=DocumentType)
    expires_on = models.DateField()
    file = models.FileField(upload_to=document_upload_to, storage=private_storage)
    file_checksum_sha256 = models.CharField(max_length=64, blank=True, default="", db_index=True)
    status = models.CharField(max_length=16, choices=Status, default=Status.PENDING)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_documents",
    )

    class Meta(TimestampedModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=Status.values),
                name="registry_document_status_valid",
            ),
            models.CheckConstraint(
                condition=(
                    Q(vehicle__isnull=False, driver__isnull=True, owner__isnull=True)
                    | Q(vehicle__isnull=True, driver__isnull=False, owner__isnull=True)
                    | Q(vehicle__isnull=True, driver__isnull=True, owner__isnull=False)
                ),
                name="registry_document_single_target",
            ),
            models.UniqueConstraint(
                fields=["owner", "type", "expires_on"],
                condition=Q(owner__isnull=False),
                name="registry_document_owner_unique",
            ),
            models.UniqueConstraint(
                fields=["vehicle", "type", "expires_on"],
                condition=Q(vehicle__isnull=False),
                name="registry_document_vehicle_unique",
            ),
            models.UniqueConstraint(
                fields=["driver", "type", "expires_on"],
                condition=Q(driver__isnull=False),
                name="registry_document_driver_unique",
            ),
        ]
        indexes = [
            models.Index(
                fields=["vehicle", "status"], name="registry_document_vehicle_idx"
            ),
            models.Index(
                fields=["driver", "status"], name="registry_document_driver_idx"
            ),
            models.Index(
                fields=["expires_on", "status"], name="registry_document_expiry_idx"
            ),
        ]


class IssuedDocument(TimestampedModel):
    reference_number = models.CharField(max_length=64, unique=True)
    document_type = models.CharField(max_length=32, choices=IssuedDocumentType)
    driver = models.ForeignKey(
        Driver,
        on_delete=models.PROTECT,
        related_name="issued_documents",
        null=True,
        blank=True,
    )
    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.PROTECT,
        related_name="issued_documents",
        null=True,
        blank=True,
    )
    renewed_from = models.OneToOneField(
        "self",
        on_delete=models.PROTECT,
        related_name="renewal",
        null=True,
        blank=True,
    )
    beneficiary = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="received_issued_documents",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="approved_issued_documents",
    )
    approved_at = models.DateTimeField()
    issued_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=24,
        choices=IssuedDocumentStatus,
        default=IssuedDocumentStatus.PENDING_GENERATION,
    )
    pdf_file = models.FileField(
        upload_to=issued_document_upload_to,
        storage=private_storage,
        blank=True,
    )
    template_version = models.CharField(max_length=32)
    snapshot = models.JSONField()
    checksum_sha256 = models.CharField(max_length=64, blank=True, default="")
    verification_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    verification_token = models.TextField(null=True, blank=True, unique=True)
    idempotency_key_hash = models.CharField(max_length=64)
    payload_hash = models.CharField(max_length=64)
    is_demo = models.BooleanField(default=False)
    generation_attempts = models.PositiveSmallIntegerField(default=0)
    generation_started_at = models.DateTimeField(null=True, blank=True)
    generation_error_code = models.CharField(max_length=64, blank=True, default="")
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="revoked_issued_documents",
        null=True,
        blank=True,
    )
    revocation_reason = models.CharField(max_length=500, blank=True, default="")

    class Meta(TimestampedModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=IssuedDocumentStatus.values),
                name="registry_issued_status_valid",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        document_type=IssuedDocumentType.CAPACITY_CERTIFICATE,
                        driver__isnull=False,
                        vehicle__isnull=True,
                    )
                    | Q(
                        document_type=IssuedDocumentType.OPERATING_AUTHORIZATION,
                        driver__isnull=True,
                        vehicle__isnull=False,
                    )
                ),
                name="registry_issued_type_target_valid",
            ),
            models.CheckConstraint(
                condition=Q(revoked_at__isnull=True, revoked_by__isnull=True)
                | Q(revoked_at__isnull=False, revoked_by__isnull=False),
                name="registry_issued_revocation_complete",
            ),
            models.UniqueConstraint(
                fields=("approved_by", "idempotency_key_hash"),
                name="registry_issued_idempotency_uniq",
            ),
            models.UniqueConstraint(
                fields=("driver", "document_type", "is_demo"),
                condition=Q(
                    driver__isnull=False,
                    status__in=(
                        IssuedDocumentStatus.PENDING_GENERATION,
                        IssuedDocumentStatus.GENERATION_FAILED,
                    ),
                ),
                name="registry_issued_driver_active_uniq",
            ),
            models.UniqueConstraint(
                fields=("vehicle", "document_type", "is_demo"),
                condition=Q(
                    vehicle__isnull=False,
                    status__in=(
                        IssuedDocumentStatus.PENDING_GENERATION,
                        IssuedDocumentStatus.GENERATION_FAILED,
                    ),
                ),
                name="registry_issued_vehicle_active_uniq",
            ),
        ]
        indexes = [
            models.Index(
                fields=("driver", "document_type", "status", "expires_at"),
                name="reg_issued_drv_stat_exp_idx",
            ),
            models.Index(
                fields=("vehicle", "document_type", "status", "expires_at"),
                name="reg_issued_veh_stat_exp_idx",
            ),
            models.Index(
                fields=("status", "generation_started_at"),
                name="reg_issued_generation_idx",
            ),
        ]

    @property
    def effective_status(self):
        if (
            self.status == IssuedDocumentStatus.ISSUED
            and self.expires_at is not None
            and self.expires_at <= timezone.now()
        ):
            return "EXPIRED"
        return self.status

    @property
    def is_valid(self):
        return (
            not self.is_demo
            and self.status == IssuedDocumentStatus.ISSUED
            and self.revoked_at is None
            and (self.expires_at is None or self.expires_at > timezone.now())
        )


class IssuedDocumentAudit(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    issued_document = models.ForeignKey(
        IssuedDocument,
        on_delete=models.PROTECT,
        related_name="audit_entries",
    )
    action = models.CharField(max_length=8, choices=IssuedDocumentAction)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="issued_document_audits",
    )
    reason = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "id")
        indexes = [
            models.Index(
                fields=("issued_document", "created_at"),
                name="reg_issued_audit_date_idx",
            ),
        ]


class Assignment(TimestampedModel):
    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.PROTECT,
        related_name="assignments",
    )
    driver = models.ForeignKey(
        Driver,
        on_delete=models.PROTECT,
        related_name="assignments",
    )
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_assignments",
    )

    class Meta(TimestampedModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=Q(ends_at__isnull=True) | Q(ends_at__gt=F("starts_at")),
                name="registry_assignment_period_valid",
            ),
            models.UniqueConstraint(
                fields=["vehicle", "driver", "starts_at"],
                name="registry_assignment_unique",
            ),
        ]
        indexes = [
            models.Index(
                fields=["vehicle", "starts_at"], name="registry_assign_vehicle_idx"
            ),
            models.Index(
                fields=["driver", "starts_at"], name="registry_assign_driver_idx"
            ),
        ]


class ValidationAudit(models.Model):
    class EntityType(models.TextChoices):
        OWNER = "OWNER", "Propriétaire"
        DRIVER = "DRIVER", "Chauffeur"
        VEHICLE = "VEHICLE", "Véhicule"
        DOCUMENT = "DOCUMENT", "Document"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entity_type = models.CharField(max_length=16, choices=EntityType)
    entity_id = models.UUIDField()
    decision = models.CharField(max_length=10, choices=Decision)
    reason = models.CharField(max_length=500, blank=True, default="")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="registry_validations",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "id")
        indexes = [
            models.Index(
                fields=["entity_type", "entity_id"], name="registry_audit_entity_idx"
            ),
        ]
