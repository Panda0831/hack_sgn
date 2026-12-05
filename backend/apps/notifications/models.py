import uuid

from django.conf import settings
from django.db import models


class NotificationType(models.TextChoices):
    DOCUMENT_VALIDATED = "DOCUMENT_VALIDATED", "Document validé"
    DOCUMENT_REJECTED = "DOCUMENT_REJECTED", "Document refusé"
    ASSIGNMENT_CREATED = "ASSIGNMENT_CREATED", "Affectation créée"
    INSPECTION_CREATED = "INSPECTION_CREATED", "Contrôle effectué"
    ANOMALY_DETECTED = "ANOMALY_DETECTED", "Anomalie suspectée"
    REPORT_READY = "REPORT_READY", "Rapport disponible"
    DOCUMENT_EXPIRING = "DOCUMENT_EXPIRING", "Document proche de l'échéance"
    USSD_SIMULATION = "USSD_SIMULATION", "Simulation USSD"
    ISSUED_DOCUMENT_READY = "ISSUED_DOCUMENT_READY", "Document administratif disponible"
    ISSUED_DOCUMENT_REVOKED = "ISSUED_DOCUMENT_REVOKED", "Document administratif révoqué"
    ISSUED_DOCUMENT_GENERATION_FAILED = (
        "ISSUED_DOCUMENT_GENERATION_FAILED",
        "Échec de génération du document administratif",
    )
    AUTHORITY_REPORT_RECEIVED = "AUTHORITY_REPORT_RECEIVED", "Signalement reçu"
    AUTHORITY_REPORT_UPDATED = "AUTHORITY_REPORT_UPDATED", "Signalement mis à jour"


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    type = models.CharField(max_length=40, choices=NotificationType)
    message = models.CharField(max_length=280)
    reference_id = models.UUIDField(null=True, blank=True)
    deduplication_key = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "id")
        constraints = [
            models.UniqueConstraint(
                fields=("recipient", "deduplication_key"),
                name="notif_recipient_dedupe_uniq",
            ),
        ]
        indexes = [
            models.Index(
                fields=("recipient", "-created_at"),
                name="notif_recipient_created_idx",
            ),
            models.Index(
                fields=("recipient", "read_at"),
                name="notif_recipient_read_idx",
            ),
        ]

    def __str__(self):
        return f"{self.type} for {self.recipient_id}"
