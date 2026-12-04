import logging

from celery import shared_task
from django.db import DatabaseError
from django.utils import timezone

from apps.notifications.event_handlers import consume_domain_event
from apps.notifications.services import create_expiry_reminders

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def process_domain_event(self, event):
    try:
        return consume_domain_event(event)
    except DatabaseError as error:
        logger.exception(
            "Database error processing notification event %s",
            event.get("event_type"),
        )
        raise self.retry(exc=error) from error


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_daily_expiry_reminders(self):
    try:
        return create_expiry_reminders(today=timezone.localdate())
    except DatabaseError as error:
        logger.exception("Database error creating expiry reminders")
        raise self.retry(exc=error) from error
