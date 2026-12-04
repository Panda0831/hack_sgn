from datetime import timedelta

from django.utils import timezone

from apps.notifications.models import Notification, NotificationType
from apps.registry.models import IssuedDocument, IssuedDocumentStatus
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

    issued_documents = (
        IssuedDocument.objects.filter(
            status=IssuedDocumentStatus.ISSUED,
            is_demo=False,
            revoked_at__isnull=True,
            expires_at__date__gte=today,
            expires_at__date__lte=today + timedelta(days=30),
        )
        .select_related("beneficiary")
        .order_by("expires_at", "pk")
    )
    for document in issued_documents:
        expiry_date = timezone.localtime(document.expires_at).date()
        days_until_expiry = (expiry_date - today).days
        if days_until_expiry not in REMINDER_DAYS or not document.beneficiary.is_active:
            continue
        if days_until_expiry:
            day_word = "jour" if days_until_expiry == 1 else "jours"
            message = (
                f"Votre document administratif expire dans "
                f"{days_until_expiry} {day_word}."
            )
        else:
            message = "Votre document administratif expire aujourd'hui."
        _, created = create_notification(
            recipient=document.beneficiary,
            notification_type=NotificationType.DOCUMENT_EXPIRING,
            message=message,
            reference_id=document.pk,
            deduplication_key=(
                f"issued-document-expiry:{document.pk}:"
                f"{expiry_date.isoformat()}:{days_until_expiry}"
            ),
        )
        created_count += int(created)
    return created_count
