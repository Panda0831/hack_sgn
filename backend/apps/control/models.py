import uuid

from django.conf import settings
from django.contrib.gis.db import models as gis_models
from django.db import models
from django.utils import timezone


class SubjectType(models.TextChoices):
    VEHICLE = "VEHICLE", "Véhicule"
    DRIVER = "DRIVER", "Chauffeur"


class InspectionResult(models.TextChoices):
    COMPLIANT = "COMPLIANT", "Conforme"
    NON_COMPLIANT = "NON_COMPLIANT", "Non conforme"
    UNKNOWN = "UNKNOWN", "Inconnu"


class QRCode(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    subject_type = models.CharField(max_length=8, choices=SubjectType)
    vehicle = models.ForeignKey(
        "registry.Vehicle",
        on_delete=models.PROTECT,
        related_name="qr_codes",
        null=True,
        blank=True,
    )
    driver = models.ForeignKey(
        "registry.Driver",
        on_delete=models.PROTECT,
        related_name="qr_codes",
        null=True,
        blank=True,
    )
    token = models.TextField(unique=True)
    kid = models.CharField(max_length=64)
    issued_at = models.DateTimeField(default=timezone.now)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="issued_qr_codes",
    )
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="revoked_qr_codes",
        null=True,
        blank=True,
    )
    revocation_reason = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-issued_at", "id")
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        subject_type=SubjectType.VEHICLE,
                        vehicle__isnull=False,
                        driver__isnull=True,
                    )
                    | models.Q(
                        subject_type=SubjectType.DRIVER,
                        driver__isnull=False,
                        vehicle__isnull=True,
                    )
                ),
                name="control_qr_subject_exclusive",
            ),
            models.UniqueConstraint(
                fields=["vehicle"],
                condition=models.Q(vehicle__isnull=False, revoked_at__isnull=True),
                name="control_qr_active_vehicle_unique",
            ),
            models.UniqueConstraint(
                fields=["driver"],
                condition=models.Q(driver__isnull=False, revoked_at__isnull=True),
                name="control_qr_active_driver_unique",
            ),
        ]
        indexes = [
            models.Index(
                fields=["subject_type", "revoked_at"],
                name="control_qr_subject_idx",
            ),
            models.Index(fields=["revoked_at"], name="control_qr_revoked_idx"),
        ]


class Inspection(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client_id = models.UUIDField(unique=True)
    vehicle = models.ForeignKey(
        "registry.Vehicle",
        on_delete=models.PROTECT,
        related_name="inspections",
        null=True,
        blank=True,
    )
    driver = models.ForeignKey(
        "registry.Driver",
        on_delete=models.PROTECT,
        related_name="inspections",
        null=True,
        blank=True,
    )
    vehicle_qr_id = models.UUIDField(null=True, blank=True)
    driver_qr_id = models.UUIDField(null=True, blank=True)
    agent = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="inspections",
    )
    inspected_at = models.DateTimeField()
    location = gis_models.PointField(srid=4326)
    result = models.CharField(max_length=16, choices=InspectionResult)
    reason_codes = models.JSONField(default=list)
    payload_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-inspected_at", "id")
        indexes = [
            models.Index(
                fields=["agent", "inspected_at"],
                name="control_inspection_agent_idx",
            ),
            models.Index(fields=["result"], name="control_inspection_result_idx"),
            models.Index(fields=["inspected_at"], name="control_inspection_time_idx"),
        ]
