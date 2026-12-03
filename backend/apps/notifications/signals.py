import logging

from django.dispatch import receiver

from apps.core.events import domain_event
from apps.notifications.event_handlers import SUPPORTED_EVENT_TYPES
from apps.notifications.tasks import process_domain_event

logger = logging.getLogger(__name__)


@receiver(
    domain_event,
    dispatch_uid="notifications.enqueue_domain_event",
)
def enqueue_domain_event(sender, event, **kwargs):
    if event.get("event_type") not in SUPPORTED_EVENT_TYPES:
        return
    try:
        process_domain_event.delay(event)
    except Exception:
        logger.exception(
            "Could not enqueue notification event %s",
            event.get("event_type"),
        )
        raise
