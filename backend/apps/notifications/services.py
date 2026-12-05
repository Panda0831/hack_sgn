from datetime import timedelta
from uuid import uuid4

from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.notifications.models import Notification, NotificationType
from apps.registry.models import Document, IssuedDocument, IssuedDocumentStatus, Status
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

        if document.owner_id:
            recipient = document.owner.user
        elif document.vehicle_id:
            recipient = document.vehicle.owner.user
        elif document.driver_id:
            recipient = document.driver.user
        else:
            continue

        if recipient is None or not recipient.is_active:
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


def simulate_ussd_expiry_reminder(*, document_id, days_until_expiry):
    """Create a visible demo notification without changing dates or contacting a gateway."""
    document = (
        Document.objects.select_related(
            "owner__user", "vehicle__owner__user", "driver__user"
        )
        .filter(pk=document_id, status=Status.ACTIVE)
        .first()
    )
    if document is None:
        raise ValidationError({"document_id": ["Document actif introuvable."]})

    if document.owner_id:
        profile = document.owner
        recipient = profile.user
    elif document.vehicle_id:
        profile = document.vehicle.owner
        recipient = profile.user
    else:
        profile = document.driver
        recipient = profile.user

    if recipient is None or not recipient.is_active:
        raise ValidationError(
            {"document_id": ["Le bénéficiaire n’a pas de compte actif pour recevoir la simulation."]}
        )

    if days_until_expiry == 0:
        timing = "expire aujourd’hui"
    else:
        day_word = "jour" if days_until_expiry == 1 else "jours"
        timing = f"expire dans {days_until_expiry} {day_word}"
    document_name = document.get_type_display()
    message = (
        f"[SIMULATION USSD] Votre document {document_name} {timing} "
        f"({document.expires_on:%d/%m/%Y}). Renouvelez-le auprès du service municipal."
    )
    notification, _ = create_notification(
        recipient=recipient,
        notification_type=NotificationType.USSD_SIMULATION,
        message=message,
        reference_id=document.pk,
        deduplication_key=f"ussd-simulation:{uuid4()}",
    )
    return {
        "notification": notification,
        "recipient_name": f"{profile.first_name} {profile.last_name}".strip(),
        "phone_number": profile.phone,
        "document_label": document_name,
        "expires_on": document.expires_on,
        "days_until_expiry": days_until_expiry,
    }
