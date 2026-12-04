import logging
from datetime import timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from celery import shared_task
from django.conf import settings
from django.core.files.base import ContentFile
from django.db import DatabaseError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.registry.events import emit_issued_document_event
from apps.registry.issued_document_pdf import (
    DocumentGenerationError,
    render_issued_document_pdf,
)
from apps.registry.models import IssuedDocument, IssuedDocumentStatus
from apps.registry.storage import private_storage

logger = logging.getLogger(__name__)
GENERATION_LEASE = timedelta(minutes=10)
MAX_RECONCILE_BATCH = 100


def _claim_generation(document_id):
    with transaction.atomic():
        document = (
            IssuedDocument.objects.select_for_update()
            .filter(pk=document_id)
            .first()
        )
        if document is None or document.status != IssuedDocumentStatus.PENDING_GENERATION:
            return None

        now = timezone.now()
        if (
            document.generation_started_at is not None
            and document.generation_started_at > now - GENERATION_LEASE
        ):
            return None
        if (
            document.generation_attempts
            >= settings.ISSUED_DOCUMENT_MAX_GENERATION_ATTEMPTS
        ):
            document.status = IssuedDocumentStatus.GENERATION_FAILED
            document.generation_started_at = None
            document.generation_error_code = "RETRIES_EXHAUSTED"
            document.save(
                update_fields=(
                    "status",
                    "generation_started_at",
                    "generation_error_code",
                    "updated_at",
                )
            )
            emit_issued_document_event(
                "issued_document.generation_failed",
                document=document,
                recipient_id=document.approved_by_id,
            )
            return None

        document.generation_attempts += 1
        document.generation_started_at = now
        document.save(
            update_fields=(
                "generation_attempts",
                "generation_started_at",
                "updated_at",
            )
        )
        return document, now


def _finish_failed_attempt(document_id, claim_time, *, final):
    with transaction.atomic():
        document = (
            IssuedDocument.objects.select_for_update()
            .filter(pk=document_id)
            .first()
        )
        if (
            document is None
            or document.status != IssuedDocumentStatus.PENDING_GENERATION
            or document.generation_started_at != claim_time
        ):
            return

        document.generation_started_at = None
        document.generation_error_code = "PDF_GENERATION_FAILED"
        if final:
            document.status = IssuedDocumentStatus.GENERATION_FAILED
        document.save(
            update_fields=(
                "status",
                "generation_started_at",
                "generation_error_code",
                "updated_at",
            )
        )
        if final:
            emit_issued_document_event(
                "issued_document.generation_failed",
                document=document,
                recipient_id=document.approved_by_id,
            )


def _delete_orphan(name):
    if not name:
        return
    try:
        private_storage.delete(name)
    except OSError:
        logger.exception("Could not remove orphan issued-document file %s", name)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def generate_issued_document(self, document_id):
    document_uuid = UUID(str(document_id))
    claimed = _claim_generation(document_uuid)
    if claimed is None:
        return "not_pending"
    document, claim_time = claimed
    stored_name = None
    completed = False

    try:
        issued_at = timezone.now()
        pdf = render_issued_document_pdf(document, issued_at=issued_at)
        path = (
            f"issued_documents/{issued_at:%Y/%m}/{document.pk}/"
            f"{uuid4().hex}.pdf"
        )
        stored_name = private_storage.save(path, ContentFile(pdf))

        with transaction.atomic():
            locked = IssuedDocument.objects.select_for_update().get(pk=document_uuid)
            if (
                locked.status != IssuedDocumentStatus.PENDING_GENERATION
                or locked.generation_started_at != claim_time
            ):
                _delete_orphan(stored_name)
                stored_name = None
                completed = True
                return "superseded"

            locked.pdf_file.name = stored_name
            locked.checksum_sha256 = sha256(pdf).hexdigest()
            locked.status = IssuedDocumentStatus.ISSUED
            locked.issued_at = issued_at
            locked.generation_started_at = None
            locked.generation_error_code = ""
            locked.save(
                update_fields=(
                    "pdf_file",
                    "checksum_sha256",
                    "status",
                    "issued_at",
                    "generation_started_at",
                    "generation_error_code",
                    "updated_at",
                )
            )
            emit_issued_document_event(
                "issued_document.ready",
                document=locked,
                recipient_id=locked.beneficiary_id,
            )
        completed = True
        return "issued"
    except (DatabaseError, DocumentGenerationError, OSError) as exc:
        _finish_failed_attempt(
            document_uuid,
            claim_time,
            final=self.request.retries >= self.max_retries,
        )
        logger.error(
            "Issued-document generation failed id=%s error_type=%s",
            document_uuid,
            type(exc).__name__,
        )
        if self.request.retries >= self.max_retries:
            raise
        raise self.retry(exc=exc) from exc
    finally:
        if stored_name and not completed:
            _delete_orphan(stored_name)


@shared_task
def reconcile_issued_document_generations():
    now = timezone.now()
    lease_deadline = now - GENERATION_LEASE
    pending = IssuedDocument.objects.filter(
        status=IssuedDocumentStatus.PENDING_GENERATION,
    ).filter(
        Q(generation_started_at__isnull=True)
        | Q(generation_started_at__lte=lease_deadline)
    )
    exhausted_ids = list(
        pending.filter(
            generation_attempts__gte=settings.ISSUED_DOCUMENT_MAX_GENERATION_ATTEMPTS
        )
        .order_by("created_at")
        .values_list("pk", flat=True)[:MAX_RECONCILE_BATCH]
    )
    for document_id in exhausted_ids:
        _claim_generation(document_id)

    queued_ids = list(
        pending.filter(
            generation_attempts__lt=settings.ISSUED_DOCUMENT_MAX_GENERATION_ATTEMPTS
        )
        .order_by("created_at")
        .values_list("pk", flat=True)[:MAX_RECONCILE_BATCH]
    )
    from apps.registry.services import enqueue_issued_document_generation

    for document_id in queued_ids:
        enqueue_issued_document_generation(document_id)
    return len(queued_ids)
