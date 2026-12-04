import logging
from uuid import UUID

from apps.accounts.models import User, UserRole
from apps.control.models import Inspection
from apps.notifications.models import NotificationType
from apps.notifications.services import create_notification
from apps.registry.models import (
    Assignment,
    Document,
    IssuedDocument,
    IssuedDocumentStatus,
)

logger = logging.getLogger(__name__)

SUPPORTED_EVENT_TYPES = frozenset(
    (
        "document.validated",
        "document.rejected",
        "assignment.created",
        "inspection.created",
        "anomaly.detected",
        "report.ready",
        "issued_document.ready",
        "issued_document.revoked",
        "issued_document.generation_failed",
    )
)


class InvalidNotificationEvent(ValueError):
    pass


def _uuid(value, field):
    try:
        return UUID(str(value))
    except (TypeError, ValueError, AttributeError) as error:
        raise InvalidNotificationEvent(f"Invalid {field}") from error


def _notification(
    *,
    event_id,
    recipient,
    notification_type,
    message,
    reference_id,
):
    _, created = create_notification(
        recipient=recipient,
        notification_type=notification_type,
        message=message,
        reference_id=reference_id,
        deduplication_key=f"event:{event_id}:{notification_type}",
    )
    return int(created)


def _document_event(event_id, event_type, payload):
    document_id = _uuid(payload.get("document_id"), "document_id")
    document = (
        Document.objects.select_related("vehicle__owner__user", "driver__user")
        .filter(pk=document_id)
        .first()
    )
    if document is None:
        raise InvalidNotificationEvent("Document does not exist")
    recipient = (
        document.vehicle.owner.user
        if document.vehicle_id
        else document.driver.user
    )
    expected_recipient = _uuid(payload.get("recipient_id"), "recipient_id")
    if recipient.pk != expected_recipient:
        raise InvalidNotificationEvent("Document recipient mismatch")

    approved = event_type == "document.validated"
    expected_decision = "APPROVE" if approved else "REJECT"
    if payload.get("decision") != expected_decision:
        raise InvalidNotificationEvent("Document decision mismatch")

    notification_type = (
        NotificationType.DOCUMENT_VALIDATED
        if approved
        else NotificationType.DOCUMENT_REJECTED
    )
    message = (
        "Votre document a été validé."
        if approved
        else "Votre document a été refusé."
    )
    return _notification(
        event_id=event_id,
        recipient=recipient,
        notification_type=notification_type,
        message=message,
        reference_id=document.pk,
    )


def _assignment_event(event_id, payload):
    assignment_id = _uuid(payload.get("assignment_id"), "assignment_id")
    vehicle_id = _uuid(payload.get("vehicle_id"), "vehicle_id")
    driver_id = _uuid(payload.get("driver_id"), "driver_id")
    assignment = (
        Assignment.objects.select_related(
            "vehicle__owner__user",
            "driver__user",
        )
        .filter(
            pk=assignment_id,
            vehicle_id=vehicle_id,
            driver_id=driver_id,
        )
        .first()
    )
    if assignment is None:
        raise InvalidNotificationEvent("Assignment recipient mismatch")

    recipients = {
        assignment.vehicle.owner.user_id: assignment.vehicle.owner.user,
        assignment.driver.user_id: assignment.driver.user,
    }
    return sum(
        _notification(
            event_id=event_id,
            recipient=recipient,
            notification_type=NotificationType.ASSIGNMENT_CREATED,
            message="Une affectation vous concernant a été créée.",
            reference_id=assignment.pk,
        )
        for recipient in recipients.values()
    )


def _inspection_event(event_id, payload):
    inspection_id = _uuid(payload.get("inspection_id"), "inspection_id")
    agent_id = _uuid(payload.get("agent_id"), "agent_id")
    inspection = (
        Inspection.objects.select_related(
            "vehicle__owner__user",
            "driver__user",
        )
        .filter(pk=inspection_id, agent_id=agent_id)
        .first()
    )
    if inspection is None:
        raise InvalidNotificationEvent("Inspection recipient mismatch")

    recipients = {}
    if inspection.vehicle_id:
        user = inspection.vehicle.owner.user
        recipients[user.pk] = user
    if inspection.driver_id:
        user = inspection.driver.user
        recipients[user.pk] = user
    return sum(
        _notification(
            event_id=event_id,
            recipient=recipient,
            notification_type=NotificationType.INSPECTION_CREATED,
            message="Un contrôle a été effectué pour votre dossier.",
            reference_id=inspection.pk,
        )
        for recipient in recipients.values()
    )


def _municipal_recipient(payload):
    recipient_id = _uuid(payload.get("recipient_id"), "recipient_id")
    recipient = User.objects.filter(
        pk=recipient_id,
        is_active=True,
        role__in=(
            UserRole.MUNICIPAL_AGENT,
            UserRole.DECISION_MAKER,
            UserRole.ADMIN,
        ),
    ).first()
    if recipient is None:
        raise InvalidNotificationEvent("Recipient is not an active municipal user")
    return recipient


def _anomaly_event(event_id, payload):
    recipient = _municipal_recipient(payload)
    reference_id = _uuid(payload.get("reference_id"), "reference_id")
    anomaly_type = payload.get("anomaly_type")
    if not isinstance(anomaly_type, str) or not anomaly_type:
        raise InvalidNotificationEvent("Invalid anomaly_type")
    return _notification(
        event_id=event_id,
        recipient=recipient,
        notification_type=NotificationType.ANOMALY_DETECTED,
        message="Une anomalie suspectée nécessite une vérification.",
        reference_id=reference_id,
    )


def _report_event(event_id, payload):
    recipient = _municipal_recipient(payload)
    report_id = _uuid(payload.get("report_id"), "report_id")
    return _notification(
        event_id=event_id,
        recipient=recipient,
        notification_type=NotificationType.REPORT_READY,
        message="Votre rapport demandé est disponible.",
        reference_id=report_id,
    )


def _issued_document_event(event_id, event_type, payload):
    document_id = _uuid(payload.get("issued_document_id"), "issued_document_id")
    document = IssuedDocument.objects.filter(pk=document_id).first()
    if document is None:
        raise InvalidNotificationEvent("Issued document does not exist")
    recipient_id = _uuid(payload.get("recipient_id"), "recipient_id")

    if event_type == "issued_document.ready":
        expected_recipient = document.beneficiary_id
        expected_status = IssuedDocumentStatus.ISSUED
        notification_type = NotificationType.ISSUED_DOCUMENT_READY
        message = "Votre document administratif est disponible."
    elif event_type == "issued_document.revoked":
        expected_recipient = document.beneficiary_id
        expected_status = IssuedDocumentStatus.REVOKED
        notification_type = NotificationType.ISSUED_DOCUMENT_REVOKED
        message = "Le statut de votre document administratif a été mis à jour."
    else:
        expected_recipient = document.approved_by_id
        expected_status = IssuedDocumentStatus.GENERATION_FAILED
        notification_type = NotificationType.ISSUED_DOCUMENT_GENERATION_FAILED
        message = "La génération d’un document administratif nécessite une reprise."

    if (
        recipient_id != expected_recipient
        or document.status != expected_status
    ):
        raise InvalidNotificationEvent("Issued-document event does not match state")
    recipient = User.objects.filter(pk=recipient_id, is_active=True).first()
    if recipient is None:
        return 0
    return _notification(
        event_id=event_id,
        recipient=recipient,
        notification_type=notification_type,
        message=message,
        reference_id=document.pk,
    )


def consume_domain_event(event):
    event_type = event.get("event_type")
    if event_type not in SUPPORTED_EVENT_TYPES:
        return 0

    event_id = _uuid(event.get("event_id"), "event_id")
    payload = event.get("payload")
    if not isinstance(payload, dict):
        raise InvalidNotificationEvent("Invalid event payload")

    if event_type in {"document.validated", "document.rejected"}:
        return _document_event(event_id, event_type, payload)
    if event_type == "assignment.created":
        return _assignment_event(event_id, payload)
    if event_type == "inspection.created":
        return _inspection_event(event_id, payload)
    if event_type == "anomaly.detected":
        return _anomaly_event(event_id, payload)
    if event_type == "report.ready":
        return _report_event(event_id, payload)
    if event_type in {
        "issued_document.ready",
        "issued_document.revoked",
        "issued_document.generation_failed",
    }:
        return _issued_document_event(event_id, event_type, payload)
    return 0
