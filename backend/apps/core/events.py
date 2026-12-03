from copy import deepcopy
from datetime import UTC, datetime
from uuid import uuid4

from django.db import transaction
from django.dispatch import Signal

domain_event = Signal()


def publish_event(event_type, *, payload, using="default"):
    """Dispatch a snapshot after the outer transaction commits on this database."""
    event_id = uuid4()
    event = {
        "event_id": str(event_id),
        "event_type": event_type,
        "occurred_at": datetime.now(UTC).isoformat(),
        "payload": deepcopy(payload),
    }
    transaction.on_commit(
        lambda: domain_event.send_robust(sender=publish_event, event=event), using=using
    )
    return event_id
