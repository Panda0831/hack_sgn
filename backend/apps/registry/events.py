from django.dispatch import Signal

from apps.core.events import domain_event, publish_event

# Compatibility for existing in-process subscribers, all delivery goes through Core.
owner_validated = Signal()
driver_validated = Signal()
vehicle_validated = Signal()
document_validated = Signal()
assignment_created = Signal()

_VALIDATION_SIGNALS = {
    "OWNER": owner_validated,
    "DRIVER": driver_validated,
    "VEHICLE": vehicle_validated,
    "DOCUMENT": document_validated,
}


def _legacy_receivers(sender, event, **kwargs):
    payload = event["payload"]
    if event["event_type"] == "assignment.created":
        assignment_created.send_robust(sender=None, **payload)
    elif event["event_type"] in {
        f"{entity.lower()}.{decision}"
        for entity in _VALIDATION_SIGNALS for decision in ("validated", "rejected")
    }:
        _VALIDATION_SIGNALS[payload["entity_type"]].send_robust(sender=None, **payload)


domain_event.connect(_legacy_receivers, dispatch_uid="registry.legacy_events")


def emit_validation(obj, decision):
    entity_type = type(obj).__name__.upper()
    if entity_type in ("OWNER", "DRIVER"):
        recipient_id = obj.user_id
    elif entity_type == "VEHICLE":
        recipient_id = obj.owner.user_id
    else:
        recipient_id = obj.vehicle.owner.user_id if obj.vehicle_id else obj.driver.user_id
    publish_event(
        f"{entity_type.lower()}.{'validated' if decision == 'APPROVE' else 'rejected'}",
        payload={
            "entity_type": entity_type, "entity_id": str(obj.pk),
            f"{entity_type.lower()}_id": str(obj.pk),
            "recipient_id": str(recipient_id), "decision": decision, "status": obj.status,
        },
    )


def emit_assignment_created(assignment):
    publish_event("assignment.created", payload={
        "assignment_id": str(assignment.pk), "vehicle_id": str(assignment.vehicle_id),
        "driver_id": str(assignment.driver_id),
    })


def emit_issued_document_event(event_type, *, document, recipient_id):
    if event_type not in {
        "issued_document.ready",
        "issued_document.revoked",
        "issued_document.generation_failed",
    }:
        raise ValueError("Unsupported issued-document event.")
    publish_event(
        event_type,
        payload={
            "issued_document_id": str(document.pk),
            "recipient_id": str(recipient_id),
        },
    )
