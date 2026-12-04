import hashlib
import json
import logging
import re
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from kombu.exceptions import OperationalError
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.models import UserRole
from apps.accounts.selectors import get_user_role
from apps.control.signing import (
    TokenError,
    sign_issued_document_token,
    verify_issued_document_token,
)
from apps.core.errors import Conflict, DependencyUnavailable
from apps.registry.events import (
    emit_assignment_created,
    emit_issued_document_event,
    emit_validation,
)
from apps.registry.models import (
    Assignment,
    Decision,
    Document,
    DocumentType,
    Driver,
    IssuedDocument,
    IssuedDocumentAction,
    IssuedDocumentAudit,
    IssuedDocumentStatus,
    IssuedDocumentType,
    Owner,
    Status,
    ValidationAudit,
    Vehicle,
)
from apps.registry.selectors import (
    writable_assignments_for,
    writable_documents_for,
    writable_drivers_for,
    writable_owners_for,
    writable_vehicles_for,
)
from apps.registry.storage import cleanup_failed_upload, validate_upload

UNSET = object()
ACTIVE_DOCUMENT_STATUSES = (Status.PENDING, Status.ACTIVE)
DEMO_TEMPLATE_VERSION = "demo-v1"
MAX_IDEMPOTENCY_KEY_LENGTH = 128
OFFICIAL_TEMPLATE_VERSIONS = {}
logger = logging.getLogger(__name__)


def _require_role(user, roles):
    if get_user_role(user) not in roles:
        raise PermissionDenied()


def _clean_plate(value):
    value = (value or "").strip()
    if not value:
        raise ValidationError({"registration_number": ["Ce champ est obligatoire."]})
    return value


def _plate_key(value):
    return re.sub(r"[^A-Z0-9]", "", (value or "").upper())


def _ensure_unique_plate(value, *, exclude_pk=None):
    key = _plate_key(value)
    if not key:
        raise ValidationError({"registration_number": ["Numéro invalide."]})
    queryset = Vehicle.objects.only("id", "registration_number")
    if exclude_pk is not None:
        queryset = queryset.exclude(pk=exclude_pk)
    if any(_plate_key(vehicle.registration_number) == key for vehicle in queryset):
        raise Conflict()


def _validate_file(upload):
    try:
        return validate_upload(upload)
    except DjangoValidationError as exc:
        raise ValidationError({"file": exc.messages}) from exc


def _validate_period(starts_at, ends_at):
    if ends_at is not None and ends_at <= starts_at:
        raise ValidationError({"ends_at": ["La fin doit suivre le début."]})


def _as_datetime(value):
    if value is None:
        return timezone.now()
    if isinstance(value, datetime):
        if timezone.is_naive(value):
            return timezone.make_aware(value)
        return value
    if isinstance(value, date):
        return timezone.make_aware(datetime.combine(value, time.min))
    return value


def _as_date(value):
    if value is None:
        return timezone.now().date()
    if isinstance(value, datetime):
        return value.date()
    return value


def register_owner(*, user):
    _require_role(user, (UserRole.OWNER,))
    try:
        with transaction.atomic():
            return Owner.objects.create(user=user)
    except IntegrityError as exc:
        raise Conflict() from exc


def register_driver(*, user):
    _require_role(user, (UserRole.DRIVER,))
    try:
        with transaction.atomic():
            return Driver.objects.create(user=user)
    except IntegrityError as exc:
        raise Conflict() from exc


def create_vehicle(*, actor, registration_number, type, declared_zone=""):
    _require_role(actor, (UserRole.OWNER,))
    owner = Owner.objects.filter(user=actor).first()
    if owner is None:
        raise Conflict()
    plate = _clean_plate(registration_number)
    _ensure_unique_plate(plate)
    try:
        return Vehicle.objects.create(
            owner=owner,
            registration_number=plate,
            type=type,
            declared_zone=(declared_zone or "").strip(),
        )
    except IntegrityError as exc:
        raise Conflict() from exc


@transaction.atomic
def update_vehicle(
    *,
    actor,
    vehicle,
    registration_number=None,
    declared_zone=None,
    type=None,
    photo=None,
):
    if not writable_vehicles_for(actor).filter(pk=vehicle.pk).exists():
        raise NotFound()
    vehicle = Vehicle.objects.select_for_update().get(pk=vehicle.pk)
    if type is not None and type != vehicle.type:
        raise ValidationError({"type": ["Le type n’est pas modifiable."]})
    if registration_number is not None:
        plate = _clean_plate(registration_number)
        if _plate_key(plate) != _plate_key(vehicle.registration_number):
            _ensure_unique_plate(plate, exclude_pk=vehicle.pk)
        vehicle.registration_number = plate
    if declared_zone is not None:
        vehicle.declared_zone = declared_zone.strip()
    previous_photo = vehicle.photo.name
    if photo is not None:
        try:
            extension = validate_upload(photo, images_only=True)
        except DjangoValidationError as exc:
            raise ValidationError({"photo": exc.messages}) from exc
        photo.name = f"photo{extension}"
        vehicle.photo = photo
    try:
        with cleanup_failed_upload(vehicle.photo, previous_photo):
            vehicle.save()
    except IntegrityError as exc:
        raise Conflict() from exc
    return vehicle


def create_document(*, actor, type, expires_on, file, vehicle_id=None, driver_id=None):
    if (vehicle_id is None) == (driver_id is None):
        raise ValidationError(
            {"target": ["Indiquer un véhicule ou un chauffeur, pas les deux."]}
        )
    if vehicle_id is not None:
        vehicle = writable_vehicles_for(actor).filter(pk=vehicle_id).first()
        if vehicle is None:
            raise NotFound()
        driver = None
    else:
        if get_user_role(actor) in (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN):
            driver = Driver.objects.filter(pk=driver_id).first()
        else:
            driver = writable_drivers_for(actor).filter(pk=driver_id).first()
        if driver is None:
            raise NotFound()
        vehicle = None
    extension = _validate_file(file)
    file.name = f"upload{extension}"
    document = Document(
        vehicle=vehicle, driver=driver, type=type, expires_on=expires_on,
        file=file, uploaded_by=actor,
    )
    try:
        with cleanup_failed_upload(document.file), transaction.atomic():
            document.save(force_insert=True)
        return document
    except IntegrityError as exc:
        raise Conflict() from exc


@transaction.atomic
def update_document(*, actor, document, expires_on=None, file=None):
    if not writable_documents_for(actor).filter(pk=document.pk).exists():
        raise NotFound()
    document = Document.objects.select_for_update().get(pk=document.pk)
    if document.status != Status.PENDING and (expires_on is not None or file is not None):
        raise Conflict()
    if expires_on is not None:
        document.expires_on = expires_on
    previous_file = document.file.name
    if file is not None:
        extension = _validate_file(file)
        file.name = f"upload{extension}"
        document.file = file
    try:
        with cleanup_failed_upload(document.file, previous_file):
            document.save()
    except IntegrityError as exc:
        raise Conflict() from exc
    return document


def create_assignment(
    *,
    actor,
    vehicle_id,
    driver_id,
    starts_at,
    ends_at=None,
):
    _require_role(actor, (UserRole.OWNER, UserRole.MUNICIPAL_AGENT, UserRole.ADMIN))
    vehicle = writable_vehicles_for(actor).filter(pk=vehicle_id).first()
    if vehicle is None:
        raise NotFound()
    driver = Driver.objects.filter(pk=driver_id).first()
    if driver is None:
        raise NotFound()
    if vehicle.status != Status.ACTIVE or driver.status != Status.ACTIVE:
        raise Conflict()
    _validate_period(starts_at, ends_at)
    try:
        with transaction.atomic():
            assignment = Assignment.objects.create(
                vehicle=vehicle,
                driver=driver,
                starts_at=starts_at,
                ends_at=ends_at,
                created_by=actor,
            )
            emit_assignment_created(assignment)
    except IntegrityError as exc:
        raise Conflict() from exc
    return assignment


@transaction.atomic
def update_assignment(
    *,
    actor,
    assignment,
    starts_at=None,
    ends_at=UNSET,
):
    if not writable_assignments_for(actor).filter(pk=assignment.pk).exists():
        raise NotFound()
    assignment = Assignment.objects.select_for_update().get(pk=assignment.pk)
    if get_user_role(actor) == UserRole.DRIVER:
        if starts_at is not None:
            raise PermissionDenied()
        if ends_at is not UNSET:
            if ends_at is None or ends_at > timezone.now():
                raise PermissionDenied()
            if assignment.ends_at is not None and ends_at > assignment.ends_at:
                raise PermissionDenied()
    if starts_at is not None:
        assignment.starts_at = starts_at
    if ends_at is not UNSET:
        assignment.ends_at = ends_at
    _validate_period(assignment.starts_at, assignment.ends_at)
    try:
        assignment.save()
    except IntegrityError as exc:
        raise Conflict() from exc
    return assignment


def validate_registry_object(*, obj, actor, decision, reason=""):
    _require_role(actor, (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN))
    if decision not in Decision.values:
        raise ValidationError({"decision": ["Décision inconnue."]})
    reason = (reason or "").strip()
    if decision == Decision.REJECT and not reason:
        raise ValidationError({"reason": ["Un motif est obligatoire en cas de refus."]})
    if len(reason) > 500:
        raise ValidationError({"reason": ["Le motif dépasse 500 caractères."]})
    model = type(obj)
    entity_type = model.__name__.upper()
    with transaction.atomic():
        locked = model.objects.select_for_update().get(pk=obj.pk)
        if locked.status != Status.PENDING:
            raise Conflict()
        if (
            isinstance(locked, Document)
            and decision == Decision.APPROVE
            and locked.expires_on < timezone.now().date()
        ):
            raise Conflict()
        locked.status = (
            Status.ACTIVE if decision == Decision.APPROVE else Status.REJECTED
        )
        locked.save(update_fields=["status", "updated_at"])
        ValidationAudit.objects.create(
            entity_type=entity_type,
            entity_id=locked.pk,
            decision=decision,
            reason=reason,
            actor=actor,
        )
        emit_validation(locked, decision)
    return locked


def get_compliance_status(vehicle, at=None):
    documents = list(vehicle.documents.all())
    moment = _as_datetime(at)
    today = _as_date(at)
    issued_authorization = any(
        document.document_type == IssuedDocumentType.OPERATING_AUTHORIZATION
        and document.status == IssuedDocumentStatus.ISSUED
        and not document.is_demo
        and document.revoked_at is None
        and (document.expires_at is None or document.expires_at > moment)
        for document in vehicle.issued_documents.all()
    )
    if not documents and not issued_authorization:
        return None
    if vehicle.status != Status.ACTIVE:
        return False
    active = [document for document in documents if document.status == Status.ACTIVE]
    if any(document.expires_on < today for document in active):
        return False
    has_legacy_authorization = any(
        document.type == DocumentType.OPERATING_PERMIT for document in active
    )
    if not has_legacy_authorization and not issued_authorization:
        return False
    return True


def _document_snapshot(document):
    return {
        "id": str(document.pk),
        "type": document.type,
        "expires_on": document.expires_on.isoformat(),
        "status": document.status,
    }


def get_vehicle_snapshot(vehicle):
    return {
        "id": str(vehicle.pk),
        "registration_number": vehicle.registration_number,
        "type": vehicle.type,
        "owner_id": str(vehicle.owner_id),
        "status": vehicle.status,
        "is_compliant": get_compliance_status(vehicle),
        "documents": [
            _document_snapshot(document) for document in vehicle.documents.all()
        ],
    }


def get_driver_snapshot(driver):
    return {
        "id": str(driver.pk),
        "user_id": str(driver.user_id),
        "status": driver.status,
        "documents": [
            _document_snapshot(document) for document in driver.documents.all()
        ],
    }


def verify_assignment(vehicle=None, driver=None, at=None, *, vehicle_id=None, driver_id=None):
    canonical = vehicle_id is not None or driver_id is not None
    if canonical:
        vehicle = Vehicle.objects.filter(pk=vehicle_id).first()
        driver = Driver.objects.filter(pk=driver_id).first()
        if vehicle is None or driver is None:
            return {"status": "UNKNOWN", "reason_code": "RECORD_NOT_FOUND"}
    result = _assignment_details(vehicle, driver, at)
    if canonical:
        return {
            "status": "VALID" if result["is_valid"] else "INVALID",
            "reason_code": result["reason_codes"][0] if result["reason_codes"] else "ASSIGNMENT_ACTIVE",
        }
    return result


def _assignment_details(vehicle, driver, at=None):
    moment = _as_datetime(at)
    reasons = []
    if vehicle.status != Status.ACTIVE:
        reasons.append("VEHICLE_INACTIVE")
    if driver.status != Status.ACTIVE:
        reasons.append("DRIVER_INACTIVE")
    queryset = Assignment.objects.filter(vehicle=vehicle, driver=driver)
    active = (
        queryset.filter(starts_at__lte=moment)
        .filter(Q(ends_at__isnull=True) | Q(ends_at__gt=moment))
        .order_by("-starts_at", "-pk")
        .first()
    )
    if active is not None:
        return {
            "is_valid": not reasons,
            "assignment_id": str(active.pk),
            "reason_codes": reasons,
        }
    if queryset.filter(starts_at__gt=moment).exists():
        reasons.append("ASSIGNMENT_NOT_STARTED")
    elif queryset.exists():
        reasons.append("ASSIGNMENT_EXPIRED")
    else:
        reasons.append("NO_ASSIGNMENT")
    return {"is_valid": False, "assignment_id": None, "reason_codes": reasons}


def find_duplicate_records():
    vehicle_groups = defaultdict(list)
    for pk, plate in Vehicle.objects.order_by("registration_number", "pk").values_list(
        "pk", "registration_number"
    ):
        vehicle_groups[_plate_key(plate)].append(str(pk))
    vehicles = [
        {"entity_type": "VEHICLE", "key": key, "ids": sorted(ids)}
        for key, ids in sorted(vehicle_groups.items())
        if len(ids) > 1
    ]

    document_groups = defaultdict(list)
    for pk, vehicle_id, driver_id, type in (
        Document.objects.filter(status__in=ACTIVE_DOCUMENT_STATUSES)
        .order_by("type", "pk")
        .values_list("pk", "vehicle_id", "driver_id", "type")
    ):
        target = f"vehicle:{vehicle_id}" if vehicle_id else f"driver:{driver_id}"
        document_groups[(target, type)].append(str(pk))
    documents = [
        {"entity_type": "DOCUMENT", "key": f"{target}:{type}", "ids": sorted(ids)}
        for (target, type), ids in sorted(document_groups.items())
        if len(ids) > 1
    ]

    assignment_groups = defaultdict(list)
    for assignment in Assignment.objects.order_by(
        "vehicle_id", "driver_id", "starts_at", "pk"
    ):
        assignment_groups[(assignment.vehicle_id, assignment.driver_id)].append(
            assignment
        )
    assignments = []
    for (vehicle_id, driver_id), group in sorted(assignment_groups.items()):
        for previous, current in zip(group, group[1:]):
            if previous.ends_at is None or previous.ends_at > current.starts_at:
                assignments.append(
                    {
                        "entity_type": "ASSIGNMENT",
                        "key": f"{vehicle_id}:{driver_id}",
                        "ids": sorted([str(previous.pk), str(current.pk)]),
                    }
                )

    owner_groups = defaultdict(list)
    for pk, user_id in Owner.objects.order_by("user_id", "pk").values_list(
        "pk", "user_id"
    ):
        owner_groups[user_id].append(str(pk))
    owners = [
        {"entity_type": "OWNER", "key": str(user_id), "ids": sorted(ids)}
        for user_id, ids in sorted(owner_groups.items())
        if len(ids) > 1
    ]
    driver_groups = defaultdict(list)
    for pk, user_id in Driver.objects.order_by("user_id", "pk").values_list(
        "pk", "user_id"
    ):
        driver_groups[user_id].append(str(pk))
    drivers = [
        {"entity_type": "DRIVER", "key": str(user_id), "ids": sorted(ids)}
        for user_id, ids in sorted(driver_groups.items())
        if len(ids) > 1
    ]
    return {
        "vehicles": vehicles,
        "documents": documents,
        "assignments": assignments,
        "owners": owners,
        "drivers": drivers,
    }


def get_expiring_documents(days=30, at=None):
    if days < 0:
        raise ValidationError({"days": ["La fenêtre doit être positive."]})
    today = _as_date(at)
    return (
        Document.objects.filter(
            status=Status.ACTIVE,
            expires_on__gte=today,
            expires_on__lte=today + timedelta(days=days),
        )
        .select_related("vehicle__owner__user", "driver__user")
        .order_by("expires_on", "pk")
    )


@transaction.atomic
def update_profile(*, actor, profile, **fields):
    queryset = writable_owners_for(actor) if isinstance(profile, Owner) else writable_drivers_for(actor)
    locked = queryset.select_for_update().filter(pk=profile.pk).first()
    if locked is None:
        raise NotFound()
    for field, value in fields.items():
        if field not in {"first_name", "last_name", "phone"}:
            raise ValidationError({field: ["Champ non autorisé."]})
        setattr(locked, field, value)
    locked.save(update_fields=[*fields, "updated_at"])
    return locked


def _issued_document_policy(document_type):
    if settings.ISSUED_DOCUMENT_DEMO_MODE:
        return {
            "template_version": DEMO_TEMPLATE_VERSION,
            "is_demo": True,
            "expires_at": None,
        }

    rules = settings.ISSUED_DOCUMENT_RULES.get(document_type)
    if not isinstance(rules, dict) or rules.get("approved") is not True:
        raise DependencyUnavailable(
            "Les règles municipales de délivrance ne sont pas configurées."
        )
    template_version = rules.get("template_version")
    if template_version not in OFFICIAL_TEMPLATE_VERSIONS.get(document_type, {}):
        raise DependencyUnavailable(
            "Aucun modèle officiel approuvé n'est disponible."
        )
    validity_days = rules.get("validity_days")
    if type(validity_days) is not int or validity_days <= 0:
        raise DependencyUnavailable(
            "La durée réglementaire du document n'est pas configurée."
        )
    return {
        "template_version": template_version,
        "is_demo": False,
        "expires_at": timezone.now() + timedelta(days=validity_days),
    }


def _issued_document_target(*, document_type, driver_id, vehicle_id):
    if document_type == IssuedDocumentType.CAPACITY_CERTIFICATE:
        if driver_id is None or vehicle_id is not None:
            raise ValidationError(
                {"target": ["Un certificat de capacité exige uniquement driver_id."]}
            )
        driver = (
            Driver.objects.select_for_update()
            .select_related("user")
            .filter(pk=driver_id)
            .first()
        )
        if driver is None:
            raise NotFound()
        return driver, None, driver.user

    if document_type == IssuedDocumentType.OPERATING_AUTHORIZATION:
        if vehicle_id is None or driver_id is not None:
            raise ValidationError(
                {"target": ["Une autorisation exige uniquement vehicle_id."]}
            )
        vehicle = (
            Vehicle.objects.select_for_update()
            .select_related("owner__user")
            .filter(pk=vehicle_id)
            .first()
        )
        if vehicle is None:
            raise NotFound()
        return None, vehicle, vehicle.owner.user

    raise ValidationError({"document_type": ["Type de document inconnu."]})


def _require_issued_document_eligibility(
    *, document_type, driver=None, vehicle=None, beneficiary=None
):
    today = timezone.localdate()
    if (
        beneficiary is None
        or not beneficiary.is_active
        or get_user_role(beneficiary)
        != (
            UserRole.DRIVER
            if document_type == IssuedDocumentType.CAPACITY_CERTIFICATE
            else UserRole.OWNER
        )
    ):
        raise Conflict()

    if document_type == IssuedDocumentType.CAPACITY_CERTIFICATE:
        if driver.status != Status.ACTIVE:
            raise Conflict()
        eligible = Document.objects.filter(
            driver=driver,
            type=DocumentType.DRIVER_LICENSE,
            status=Status.ACTIVE,
            expires_on__gte=today,
        ).exists()
        if not eligible:
            raise Conflict()
        return

    if vehicle.status != Status.ACTIVE or vehicle.owner.status != Status.ACTIVE:
        raise Conflict()
    for supporting_type in (DocumentType.INSURANCE, DocumentType.REGISTRATION_CARD):
        if not Document.objects.filter(
            vehicle=vehicle,
            type=supporting_type,
            status=Status.ACTIVE,
            expires_on__gte=today,
        ).exists():
            raise Conflict()


def _issued_document_snapshot(
    *, document_type, driver=None, vehicle=None
):
    if document_type == IssuedDocumentType.CAPACITY_CERTIFICATE:
        name = " ".join((driver.first_name, driver.last_name)).strip()
        return {
            "document_title": IssuedDocumentType.CAPACITY_CERTIFICATE.label,
            "beneficiary_name": name or "Chauffeur",
            "driver_name": name or "Chauffeur",
        }

    name = " ".join((vehicle.owner.first_name, vehicle.owner.last_name)).strip()
    return {
        "document_title": IssuedDocumentType.OPERATING_AUTHORIZATION.label,
        "beneficiary_name": name or "Propriétaire",
        "registration_number": vehicle.registration_number,
        "vehicle_type": vehicle.get_type_display(),
        "declared_zone": vehicle.declared_zone,
    }


def _document_payload_hash(*, document_type, driver_id, vehicle_id):
    value = json.dumps(
        {
            "document_type": document_type,
            "driver_id": str(driver_id) if driver_id else None,
            "vehicle_id": str(vehicle_id) if vehicle_id else None,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(value.encode()).hexdigest()


def enqueue_issued_document_generation(document_id):
    from apps.registry.tasks import generate_issued_document

    try:
        generate_issued_document.delay(str(document_id))
    except (OperationalError, OSError):
        logger.exception(
            "Could not enqueue issued-document generation id=%s", document_id
        )


def _retry_issued_document(existing, payload_hash):
    if existing.payload_hash != payload_hash:
        raise Conflict()
    if existing.status == IssuedDocumentStatus.GENERATION_FAILED:
        existing.status = IssuedDocumentStatus.PENDING_GENERATION
        existing.generation_error_code = ""
        existing.generation_started_at = None
        existing.generation_attempts = 0
        existing.save(
            update_fields=(
                "status",
                "generation_error_code",
                "generation_started_at",
                "generation_attempts",
                "updated_at",
            )
        )
        IssuedDocumentAudit.objects.create(
            issued_document=existing,
            action=IssuedDocumentAction.RETRY,
            actor=existing.approved_by,
        )
    if (
        existing.status == IssuedDocumentStatus.PENDING_GENERATION
        and existing.generation_started_at is None
    ):
        transaction.on_commit(
            lambda document_id=existing.pk: enqueue_issued_document_generation(
                document_id
            )
        )
    return existing, False


@transaction.atomic
def issue_issued_document(
    *,
    actor,
    document_type,
    driver_id=None,
    vehicle_id=None,
    idempotency_key,
):
    _require_role(actor, (UserRole.MUNICIPAL_AGENT,))
    if document_type not in IssuedDocumentType.values:
        raise ValidationError({"document_type": ["Type de document inconnu."]})
    if (
        not isinstance(idempotency_key, str)
        or not idempotency_key
        or len(idempotency_key) > MAX_IDEMPOTENCY_KEY_LENGTH
        or any(ord(character) < 33 or ord(character) > 126 for character in idempotency_key)
    ):
        raise ValidationError(
            {"Idempotency-Key": ["Une clé ASCII de 1 à 128 caractères est requise."]}
        )
    policy = _issued_document_policy(document_type)
    payload_hash = _document_payload_hash(
        document_type=document_type,
        driver_id=driver_id,
        vehicle_id=vehicle_id,
    )
    key_hash = hashlib.sha256(idempotency_key.encode()).hexdigest()

    existing = (
        IssuedDocument.objects.select_for_update()
        .filter(approved_by=actor, idempotency_key_hash=key_hash)
        .first()
    )
    if existing is not None:
        return _retry_issued_document(existing, payload_hash)

    driver, vehicle, beneficiary = _issued_document_target(
        document_type=document_type,
        driver_id=driver_id,
        vehicle_id=vehicle_id,
    )
    existing = (
        IssuedDocument.objects.select_for_update()
        .filter(approved_by=actor, idempotency_key_hash=key_hash)
        .first()
    )
    if existing is not None:
        return _retry_issued_document(existing, payload_hash)
    _require_issued_document_eligibility(
        document_type=document_type,
        driver=driver,
        vehicle=vehicle,
        beneficiary=beneficiary,
    )
    target_filter = {"driver": driver} if driver is not None else {"vehicle": vehicle}
    now = timezone.now()
    active_documents = IssuedDocument.objects.filter(
        document_type=document_type,
        is_demo=policy["is_demo"],
        **target_filter,
    ).filter(
        Q(
            status__in=(
                IssuedDocumentStatus.PENDING_GENERATION,
                IssuedDocumentStatus.GENERATION_FAILED,
            )
        )
        | Q(
            status=IssuedDocumentStatus.ISSUED,
            expires_at__isnull=True,
        )
        | Q(
            status=IssuedDocumentStatus.ISSUED,
            expires_at__gt=now,
        )
    )
    if active_documents.exists():
        raise Conflict()

    document_id = uuid4()
    approved_at = timezone.now()
    verification_id = uuid4()
    token = sign_issued_document_token(
        document_id=document_id,
        verification_id=verification_id,
        document_type=document_type,
        approved_at=approved_at,
    )
    document = IssuedDocument(
        id=document_id,
        reference_number=f"DEMO-{document_id.hex.upper()}",
        document_type=document_type,
        driver=driver,
        vehicle=vehicle,
        beneficiary=beneficiary,
        approved_by=actor,
        approved_at=approved_at,
        expires_at=policy["expires_at"],
        template_version=policy["template_version"],
        snapshot=_issued_document_snapshot(
            document_type=document_type,
            driver=driver,
            vehicle=vehicle,
        ),
        verification_id=verification_id,
        verification_token=token,
        idempotency_key_hash=key_hash,
        payload_hash=payload_hash,
        is_demo=policy["is_demo"],
    )
    try:
        document.save(force_insert=True)
    except IntegrityError as exc:
        raise Conflict() from exc
    IssuedDocumentAudit.objects.create(
        issued_document=document,
        action=IssuedDocumentAction.APPROVED,
        actor=actor,
    )
    transaction.on_commit(
        lambda document_id=document.pk: enqueue_issued_document_generation(
            document_id
        )
    )
    return document, True


@transaction.atomic
def revoke_issued_document(*, actor, document_id, reason):
    _require_role(actor, (UserRole.MUNICIPAL_AGENT,))
    reason = (reason or "").strip()
    if not reason or len(reason) > 500:
        raise ValidationError(
            {"reason": ["Un motif de 1 à 500 caractères est requis."]}
        )
    document = IssuedDocument.objects.select_for_update().filter(pk=document_id).first()
    if document is None:
        raise NotFound()
    if document.status == IssuedDocumentStatus.REVOKED:
        return document

    now = timezone.now()
    document.status = IssuedDocumentStatus.REVOKED
    document.revoked_at = now
    document.revoked_by = actor
    document.revocation_reason = reason
    document.generation_started_at = None
    document.save(
        update_fields=(
            "status",
            "revoked_at",
            "revoked_by",
            "revocation_reason",
            "generation_started_at",
            "updated_at",
        )
    )
    IssuedDocumentAudit.objects.create(
        issued_document=document,
        action=IssuedDocumentAction.REVOKED,
        actor=actor,
        reason=reason,
    )
    emit_issued_document_event(
        "issued_document.revoked",
        document=document,
        recipient_id=document.beneficiary_id,
    )
    return document


def verify_issued_document(*, token):
    try:
        payload = verify_issued_document_token(token)
    except TokenError:
        raise NotFound() from None
    document = IssuedDocument.objects.filter(
        pk=payload["jti"],
        verification_id=payload["sub"],
        document_type=payload["doc_type"],
        verification_token=token,
    ).first()
    if document is None:
        raise NotFound()
    return {
        "reference_number": document.reference_number,
        "document_type": document.document_type,
        "valid": document.is_valid,
        "status": document.effective_status,
        "expires_at": document.expires_at,
        "is_demo": document.is_demo,
    }
