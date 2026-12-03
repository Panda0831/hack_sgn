from django.db import transaction
from django.dispatch import Signal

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


def _send(signal, payload):
    signal.send(sender=None, **payload)


def emit_validation(entity_type, entity_id, decision, status):
    signal = _VALIDATION_SIGNALS[entity_type]
    payload = {
        "entity_type": entity_type,
        "entity_id": str(entity_id),
        "decision": decision,
        "status": status,
    }
    transaction.on_commit(lambda: _send(signal, payload))


def emit_assignment_created(assignment):
    payload = {
        "assignment_id": str(assignment.pk),
        "vehicle_id": str(assignment.vehicle_id),
        "driver_id": str(assignment.driver_id),
    }
    transaction.on_commit(lambda: _send(assignment_created, payload))
