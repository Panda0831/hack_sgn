import uuid

from django.conf import settings
from django.contrib.gis.db import models as gis_models
from django.db import models
from django.utils import timezone

from apps.registry.storage import private_storage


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


class ReportReason(models.TextChoices):
    DOCUMENT = "DOCUMENT", "Document"
    IDENTITY = "IDENTITY", "Identité"
    ASSOCIATION = "ASSOCIATION", "Association"
    QR = "QR", "QR"
    FALSIFICATION = "FALSIFICATION", "Falsification"
    DUPLICATE = "DUPLICATE", "Doublon"
    OTHER = "OTHER", "Autre"


class ReportTargetType(models.TextChoices):
    VEHICLE = "VEHICLE", "Véhicule"
    DRIVER = "DRIVER", "Chauffeur"
    OWNER = "OWNER", "Propriétaire"
    DOCUMENT = "DOCUMENT", "Document"
    ASSIGNMENT = "ASSIGNMENT", "Association"


class AuthorityReportStatus(models.TextChoices):
    SUBMITTED = "SUBMITTED", "Soumis"
    IN_REVIEW = "IN_REVIEW", "Pris en charge"
    CONFIRMED = "CONFIRMED", "Confirmé"
    CLASSIFIED = "CLASSIFIED", "Classé sans suite"


class AuthorityReportDecision(models.TextChoices):
    CONFIRM = "CONFIRM", "Confirmer"
    CLASSIFY = "CLASSIFY", "Classer sans suite"


class AuthorityReportAnalysisStatus(models.TextChoices):
    PENDING = "PENDING", "En attente"
    RUNNING = "RUNNING", "En cours"
    READY = "READY", "Disponible"
    UNAVAILABLE = "UNAVAILABLE", "Indisponible"
    FAILED = "FAILED", "Échec"


class FraudSeverity(models.TextChoices):
    NONE = "NONE", "Aucun indice"
    LOW = "LOW", "Faible"
    MEDIUM = "MEDIUM", "Modéré"
    HIGH = "HIGH", "Élevé"
    CRITICAL = "CRITICAL", "Très élevé"


class AuthorityReport(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client_id = models.UUIDField(unique=True)
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="authority_reports",
    )
    target_type = models.CharField(max_length=16, choices=ReportTargetType)
    vehicle = models.ForeignKey(
        "registry.Vehicle",
        on_delete=models.PROTECT,
        related_name="authority_reports",
        null=True,
        blank=True,
    )
    driver = models.ForeignKey(
        "registry.Driver",
        on_delete=models.PROTECT,
        related_name="authority_reports",
        null=True,
        blank=True,
    )
    owner = models.ForeignKey(
        "registry.Owner",
        on_delete=models.PROTECT,
        related_name="authority_reports",
        null=True,
        blank=True,
    )
    document = models.ForeignKey(
        "registry.Document",
        on_delete=models.PROTECT,
        related_name="authority_reports",
        null=True,
        blank=True,
    )
    assignment = models.ForeignKey(
        "registry.Assignment",
        on_delete=models.PROTECT,
        related_name="authority_reports",
        null=True,
        blank=True,
    )
    inspection = models.ForeignKey(
        Inspection,
        on_delete=models.SET_NULL,
        related_name="authority_reports",
        null=True,
        blank=True,
    )
    context_vehicle = models.ForeignKey(
        "registry.Vehicle",
        on_delete=models.PROTECT,
        related_name="context_authority_reports",
        null=True,
        blank=True,
    )
    context_driver = models.ForeignKey(
        "registry.Driver",
        on_delete=models.PROTECT,
        related_name="context_authority_reports",
        null=True,
        blank=True,
    )
    observed_at = models.DateTimeField(default=timezone.now)
    reason_code = models.CharField(max_length=16, choices=ReportReason)
    description = models.CharField(max_length=2000)
    location = gis_models.PointField(srid=4326)
    payload_hash = models.CharField(max_length=64)
    fraud_analysis_status = models.CharField(
        max_length=16,
        choices=AuthorityReportAnalysisStatus,
        default=AuthorityReportAnalysisStatus.UNAVAILABLE,
    )
    fraud_severity = models.CharField(
        max_length=8,
        choices=FraudSeverity,
        default=FraudSeverity.NONE,
    )
    fraud_analysis = models.JSONField(default=dict)
    status = models.CharField(
        max_length=16,
        choices=AuthorityReportStatus,
        default=AuthorityReportStatus.SUBMITTED,
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="assigned_authority_reports",
        null=True,
        blank=True,
    )
    decision = models.CharField(
        max_length=16,
        choices=AuthorityReportDecision,
        blank=True,
        default="",
    )
    decision_reason = models.CharField(max_length=1000, blank=True, default="")
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="decided_authority_reports",
        null=True,
        blank=True,
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "authority_reports"
        ordering = ("-created_at", "id")
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        target_type=ReportTargetType.VEHICLE,
                        vehicle__isnull=False,
                        driver__isnull=True,
                        owner__isnull=True,
                        document__isnull=True,
                        assignment__isnull=True,
                    )
                    | models.Q(
                        target_type=ReportTargetType.DRIVER,
                        vehicle__isnull=True,
                        driver__isnull=False,
                        owner__isnull=True,
                        document__isnull=True,
                        assignment__isnull=True,
                    )
                    | models.Q(
                        target_type=ReportTargetType.OWNER,
                        vehicle__isnull=True,
                        driver__isnull=True,
                        owner__isnull=False,
                        document__isnull=True,
                        assignment__isnull=True,
                    )
                    | models.Q(
                        target_type=ReportTargetType.DOCUMENT,
                        vehicle__isnull=True,
                        driver__isnull=True,
                        owner__isnull=True,
                        document__isnull=False,
                        assignment__isnull=True,
                    )
                    | models.Q(
                        target_type=ReportTargetType.ASSIGNMENT,
                        vehicle__isnull=True,
                        driver__isnull=True,
                        owner__isnull=True,
                        document__isnull=True,
                        assignment__isnull=False,
                    )
                ),
                name="control_report_target_exclusive",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=AuthorityReportStatus.values),
                name="control_report_status_valid",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        decision="",
                        decided_by__isnull=True,
                        decided_at__isnull=True,
                    )
                    | models.Q(
                        decision__in=AuthorityReportDecision.values,
                        decided_by__isnull=False,
                        decided_at__isnull=False,
                    )
                ),
                name="control_report_decision_complete",
            ),
        ]
        indexes = [
            models.Index(fields=("status", "created_at"), name="control_report_status_idx"),
            models.Index(fields=("reporter", "created_at"), name="control_report_actor_idx"),
        ]


def report_evidence_upload_to(instance, filename):
    return f"authority_reports/{instance.report_id}/{uuid.uuid4().hex}"


class AuthorityReportEvidence(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    report = models.ForeignKey(
        AuthorityReport,
        on_delete=models.PROTECT,
        related_name="evidence",
    )
    file = models.FileField(upload_to=report_evidence_upload_to, storage=private_storage)
    checksum_sha256 = models.CharField(max_length=64)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_report_evidence",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "id")
        constraints = [
            models.UniqueConstraint(
                fields=("report", "checksum_sha256"),
                name="control_report_evidence_hash_uniq",
            ),
        ]


class AuthorityReportAudit(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    report = models.ForeignKey(
        AuthorityReport,
        on_delete=models.PROTECT,
        related_name="audit_entries",
    )
    action = models.CharField(max_length=16, choices=AuthorityReportStatus)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="authority_report_audits",
    )
    reason = models.CharField(max_length=1000, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "id")
