import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower, Upper

from apps.registry.storage import document_upload_to, photo_upload_to, private_storage


class Status(models.TextChoices):
    PENDING = "PENDING", "En attente"
    ACTIVE = "ACTIVE", "Actif"
    REJECTED = "REJECTED", "Rejeté"
    SUSPENDED = "SUSPENDED", "Suspendu"


class VehicleType(models.TextChoices):
    TUK_TUK = "TUK_TUK", "Tuk-tuk"
    CYCLO_POUSSE = "CYCLO_POUSSE", "Cyclo-pousse"


class DocumentType(models.TextChoices):
    OPERATING_PERMIT = "OPERATING_PERMIT", "Autorisation d’exploitation"
    INSURANCE = "INSURANCE", "Assurance"
    REGISTRATION_CARD = "REGISTRATION_CARD", "Carte grise"
    DRIVER_LICENSE = "DRIVER_LICENSE", "Permis de conduire"
    OTHER = "OTHER", "Autre"


class Decision(models.TextChoices):
    APPROVE = "APPROVE", "Approuver"
    REJECT = "REJECT", "Rejeter"


class TimestampedModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
        ordering = ("-created_at", "id")


class PersonProfile(TimestampedModel):
    first_name = models.CharField(max_length=150, blank=True, default="")
    last_name = models.CharField(max_length=150, blank=True, default="")
    phone = models.CharField(max_length=32, blank=True, default="")

    class Meta(TimestampedModel.Meta):
        abstract = True


class Owner(PersonProfile):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="owner_profile",
    )
    status = models.CharField(max_length=16, choices=Status, default=Status.PENDING)

    class Meta(TimestampedModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=Status.values),
                name="registry_owner_status_valid",
            ),
        ]
        indexes = [models.Index(fields=["status"], name="registry_owner_status_idx")]


class Driver(PersonProfile):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="driver_profile",
    )
    status = models.CharField(max_length=16, choices=Status, default=Status.PENDING)

    class Meta(TimestampedModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=Status.values),
                name="registry_driver_status_valid",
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
    type = models.CharField(max_length=20, choices=DocumentType)
    expires_on = models.DateField()
    file = models.FileField(upload_to=document_upload_to, storage=private_storage)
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
                    Q(vehicle__isnull=False, driver__isnull=True)
                    | Q(vehicle__isnull=True, driver__isnull=False)
                ),
                name="registry_document_single_target",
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
    decision = models.CharField(max_length=8, choices=Decision)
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
