from apps.notifications.models import Notification, NotificationType
from apps.registry.services import get_expiring_documents

REMINDER_DAYS = frozenset((30, 7, 1, 0))


def create_notification(
    *,
    recipient,
    notification_type,
    message,
    reference_id,
    deduplication_key,
):
    return Notification.objects.get_or_create(
        recipient=recipient,
        deduplication_key=deduplication_key,
        defaults={
            "type": notification_type,
            "message": message,
            "reference_id": reference_id,
        },
    )


def create_expiry_reminders(*, today):
    created_count = 0
    for document in get_expiring_documents(days=30, at=today):
        days_until_expiry = (document.expires_on - today).days
        if days_until_expiry not in REMINDER_DAYS:
            continue

        if document.vehicle_id:
            recipient = document.vehicle.owner.user
        elif document.driver_id:
            recipient = document.driver.user
        else:
            continue

        if days_until_expiry:
            day_word = "jour" if days_until_expiry == 1 else "jours"
            message = (
                f"Votre document {document.get_type_display()} expire dans "
                f"{days_until_expiry} {day_word}."
            )
        else:
            message = f"Votre document {document.get_type_display()} expire aujourd'hui."

        _, created = create_notification(
            recipient=recipient,
            notification_type=NotificationType.DOCUMENT_EXPIRING,
            message=message,
            reference_id=document.pk,
            deduplication_key=(
                "document-expiry:"
                f"{document.pk}:{document.expires_on.isoformat()}:"
                f"{days_until_expiry}"
            ),
        )
        created_count += int(created)
    return created_count
