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

from apps.accounts.models import User, UserRole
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
    CertificateTemplate,
    Decision,
    Document,
    DocumentType,
    Driver,
    IssuedDocument,
    IssuedDocumentAction,
    IssuedDocumentAudit,
    IssuedDocumentSequence,
    IssuedDocumentStatus,
    IssuedDocumentType,
    Owner,
    Status,
    ValidationAudit,
    Vehicle,
    VehicleType,
)
from apps.registry.selectors import (
    writable_assignments_for,
    writable_documents_for,
    writable_drivers_for,
    writable_vehicles_for,
)
from apps.registry.storage import cleanup_failed_upload, validate_upload

UNSET = object()
ACTIVE_DOCUMENT_STATUSES = (Status.PENDING, Status.ACTIVE)
DEMO_TEMPLATE_VERSION = "demo-v1"
MAX_IDEMPOTENCY_KEY_LENGTH = 128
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


def _file_sha256(upload):
    digest = hashlib.sha256()
    for chunk in upload.chunks():
        digest.update(chunk)
    upload.seek(0)
    return digest.hexdigest()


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
    raise PermissionDenied("Les profils sont créés par la municipalité.")


def register_driver(*, user):
    raise PermissionDenied("Les profils sont créés par la municipalité.")


def _cin_key(value):
    return re.sub(r"[^A-Z0-9]", "", (value or "").upper())


def _check_profile_duplicates(cin, *, exclude=None):
    key = _cin_key(cin)
    if not key:
        return
    for model in (Owner, Driver):
        query = (
            model.objects.exclude(pk=exclude.pk)
            if exclude and isinstance(exclude, model)
            else model.objects
        )
        if any(_cin_key(value) == key for value in query.values_list("cin", flat=True)):
            raise Conflict("Un profil utilise déjà ce CIN.")


def _validate_profile_photo(photo):
    if photo is None:
        return None
    try:
        extension = validate_upload(photo, images_only=True)
    except DjangoValidationError as exc:
        raise ValidationError({"photo": exc.messages}) from exc
    photo.name = f"profile{extension}"
    return photo


@transaction.atomic
def create_municipal_profile(*, actor, profile_type, cin, address, phone,
                             first_name, last_name, photo=None, user_id=None):
    model = Owner if profile_type == "OWNER" else Driver if profile_type == "DRIVER" else None
    if model is None:
        raise ValidationError({"profile_type": ["Type de profil invalide."]})
    expected_role = UserRole.OWNER if profile_type == "OWNER" else UserRole.DRIVER
    role = get_user_role(actor)
    if role == expected_role:
        if user_id is not None:
            raise ValidationError({"user_id": ["Un titulaire ne peut créer que son profil."]})
        user = actor
    elif role in (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN):
        user = None
        if user_id:
            user = User.objects.filter(pk=user_id).first()
            if user is None or user.role != expected_role:
                raise ValidationError({"user_id": ["Compte de type correspondant introuvable."]})
    else:
        raise PermissionDenied()
    _check_profile_duplicates(cin)
    if user is not None and model.objects.filter(user=user).exists():
        raise Conflict("Ce compte possède déjà un profil.")
    photo = _validate_profile_photo(photo)
    profile = model(
        user=user, cin=cin.strip(), address=address.strip(), phone=phone.strip(),
        first_name=first_name.strip(), last_name=last_name.strip(), photo=photo or "",
    )
    with cleanup_failed_upload(profile.photo):
        profile.save()
    return profile


def create_vehicle(*, actor, registration_number, type, declared_zone="", owner_id=None, photo=None):
    role = get_user_role(actor)
    if role not in (UserRole.OWNER, UserRole.MUNICIPAL_AGENT, UserRole.ADMIN):
        raise PermissionDenied()
    if role == UserRole.OWNER:
        owner = Owner.objects.filter(user=actor).first()
        if owner_id is not None and (owner is None or str(owner.pk) != str(owner_id)):
            raise PermissionDenied()
    else:
        owner = Owner.objects.filter(pk=owner_id).first() if owner_id else None
    if owner is None:
        raise NotFound()
    plate = _clean_plate(registration_number)
    _ensure_unique_plate(plate)
    photo = _validate_profile_photo(photo)
    try:
        vehicle = Vehicle(
            owner=owner,
            registration_number=plate,
            type=type,
            declared_zone=(declared_zone or "").strip(),
            photo=photo or "",
        )
        with cleanup_failed_upload(vehicle.photo):
            vehicle.save()
        return vehicle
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
    owner_id=None,
):
    role = get_user_role(actor)
    if not writable_vehicles_for(actor).filter(pk=vehicle.pk).exists():
        raise NotFound()
    vehicle = Vehicle.objects.select_for_update().get(pk=vehicle.pk)
    if type is not None and type != vehicle.type and role not in (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN):
        raise ValidationError({"type": ["Le type n’est pas modifiable."]})
    if owner_id is not None:
        if role not in (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN):
            raise PermissionDenied()
        owner = Owner.objects.filter(pk=owner_id).first()
        if owner is None:
            raise NotFound()
        vehicle.owner = owner
    if type is not None:
        vehicle.type = type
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


def create_document(*, actor, type, expires_on, file, owner_id=None,
                    vehicle_id=None, driver_id=None):
    role = get_user_role(actor)
    if role not in (
        UserRole.MUNICIPAL_AGENT,
        UserRole.ADMIN,
        UserRole.OWNER,
        UserRole.DRIVER,
    ):
        raise PermissionDenied()
    if sum(value is not None for value in (owner_id, vehicle_id, driver_id)) != 1:
        raise ValidationError(
            {"target": ["Indiquer exactement un propriétaire, véhicule ou chauffeur."]}
        )
    owner = None
    if owner_id is not None:
        if role == UserRole.OWNER:
            owner = Owner.objects.filter(pk=owner_id, user=actor).first()
        elif role in (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN):
            owner = Owner.objects.filter(pk=owner_id).first()
        if owner is None:
            raise NotFound()
        vehicle = driver = None
    elif vehicle_id is not None:
        if role == UserRole.OWNER:
            vehicle = Vehicle.objects.filter(pk=vehicle_id, owner__user=actor).first()
        elif role in (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN):
            vehicle = Vehicle.objects.filter(pk=vehicle_id).first()
        else:
            vehicle = None
        if vehicle is None:
            raise NotFound()
        driver = None
    else:
        if role in (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN):
            driver = Driver.objects.filter(pk=driver_id).first()
        elif role == UserRole.DRIVER:
            driver = Driver.objects.filter(pk=driver_id, user=actor).first()
        else:
            driver = None
        if driver is None:
            raise NotFound()
        vehicle = None
    extension = _validate_file(file)
    file_checksum_sha256 = _file_sha256(file)
    file.name = f"upload{extension}"
    document = Document(
        owner=owner, vehicle=vehicle, driver=driver, type=type, expires_on=expires_on,
        file=file, file_checksum_sha256=file_checksum_sha256, uploaded_by=actor,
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
        document.file_checksum_sha256 = _file_sha256(file)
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
    _require_role(actor, (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN, UserRole.OWNER))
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
    role = get_user_role(actor)
    _require_role(
        actor,
        (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN, UserRole.OWNER, UserRole.DRIVER),
    )
    if not writable_assignments_for(actor).filter(pk=assignment.pk).exists():
        raise NotFound()
    assignment = Assignment.objects.select_for_update().get(pk=assignment.pk)
    if role == UserRole.DRIVER and (
        starts_at is not None
        or ends_at is UNSET
        or ends_at is None
        or ends_at <= assignment.starts_at
        or (assignment.ends_at is not None and ends_at >= assignment.ends_at)
    ):
        raise PermissionDenied()
    if role == UserRole.OWNER and starts_at is not None:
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
    if decision in (Decision.REJECT, Decision.DEACTIVATE) and not reason:
        raise ValidationError({"reason": ["Un motif est obligatoire en cas de refus."]})
    if len(reason) > 500:
        raise ValidationError({"reason": ["Le motif dépasse 500 caractères."]})
    model = type(obj)
    entity_type = model.__name__.upper()
    with transaction.atomic():
        locked = model.objects.select_for_update().get(pk=obj.pk)
        if decision == Decision.DEACTIVATE:
            if locked.status == Status.SUSPENDED:
                raise Conflict()
            locked.status = Status.SUSPENDED
        elif locked.status != Status.PENDING:
            raise Conflict()
        if decision == Decision.APPROVE and (
            isinstance(locked, Document)
            and decision == Decision.APPROVE
            and locked.expires_on < timezone.now().date()
        ):
            raise Conflict()
        if decision != Decision.DEACTIVATE:
            locked.status = Status.ACTIVE if decision == Decision.APPROVE else Status.REJECTED
        locked.save(update_fields=["status", "updated_at"])
        ValidationAudit.objects.create(
            entity_type=entity_type,
            entity_id=locked.pk,
            decision=decision,
            reason=reason,
            actor=actor,
        )
        emit_validation(locked, decision)
        if decision == Decision.APPROVE and isinstance(locked, (Driver, Vehicle)):
            from apps.control.services import issue_qr_if_missing

            issue_qr_if_missing(
                actor=actor,
                subject_type="DRIVER" if isinstance(locked, Driver) else "VEHICLE",
                subject_id=locked.pk,
            )
    return locked


def _has_valid_issued_authorization(vehicle, *, at=None):
    from apps.registry.models import IssuedDocumentStatus

    moment = _as_datetime(at)
    return vehicle.issued_documents.filter(
        document_type=IssuedDocumentType.OPERATING_AUTHORIZATION,
        status=IssuedDocumentStatus.ISSUED,
        is_demo=False,
        revoked_at__isnull=True,
        issued_at__lte=moment,
    ).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=moment)).exists()


def get_compliance_status(vehicle, at=None):
    moment = _as_datetime(at)
    today = _as_date(at)
    documents = list(vehicle.documents.all())
    has_official_authorization = _has_valid_issued_authorization(vehicle, at=moment)
    has_issued_authorization = has_official_authorization
    has_legacy_permit = vehicle.documents.filter(
        type=DocumentType.OPERATING_PERMIT,
        status=Status.ACTIVE,
        expires_on__gte=today,
    ).exists()
    if not documents and not has_official_authorization and not has_legacy_permit:
        return None
    if vehicle.status != Status.ACTIVE:
        return False
    if has_official_authorization or has_legacy_permit:
        return True

    if not documents:
        return None
    valid_types = {
        document.type
        for document in documents
        if document.status == Status.ACTIVE
        and document.expires_on >= today
    }
    if DocumentType.OPERATING_PERMIT in valid_types:
        valid_types.add(DocumentType.OPERATING_AUTHORIZATION)
    if has_issued_authorization:
        valid_types.add(DocumentType.OPERATING_AUTHORIZATION)
    required = (
        {
            DocumentType.REGISTRATION_CARD,
            DocumentType.PATENTE,
            DocumentType.PURPLE_CARD,
            DocumentType.INSPECTION,
            DocumentType.CONFORMITY,
            DocumentType.INSURANCE,
            DocumentType.PROVISIONAL_LICENSE_1,
            DocumentType.PROVISIONAL_LICENSE_2,
            DocumentType.OPERATING_AUTHORIZATION,
        }
        if vehicle.type == "TUK_TUK"
        else {DocumentType.VIGNETTE}
    )
    return required.issubset(valid_types)


def get_vehicle_required_document_types(vehicle):
    if vehicle.type == VehicleType.TUK_TUK:
        return (
            DocumentType.REGISTRATION_CARD,
            DocumentType.PATENTE,
            DocumentType.PURPLE_CARD,
            DocumentType.INSPECTION,
            DocumentType.CONFORMITY,
            DocumentType.INSURANCE,
            DocumentType.PROVISIONAL_LICENSE_1,
            DocumentType.PROVISIONAL_LICENSE_2,
            DocumentType.OPERATING_AUTHORIZATION,
        )
    return (DocumentType.VIGNETTE,)


def get_vehicle_document_compliance_reasons(vehicle, at=None):
    today = _as_date(at)
    if _has_valid_issued_authorization(vehicle, at=at):
        return []
    if vehicle.documents.filter(
        type=DocumentType.OPERATING_PERMIT,
        status=Status.ACTIVE,
        expires_on__gte=today,
    ).exists():
        return []

    required = get_vehicle_required_document_types(vehicle)

    reasons = []
    for document_type in required:
        if (
            document_type == DocumentType.OPERATING_AUTHORIZATION
            and _has_valid_issued_authorization(vehicle, at=at)
        ):
            continue
        documents = [document for document in vehicle.documents.all() if document.type == document_type]
        if document_type == DocumentType.OPERATING_AUTHORIZATION:
            documents = [
                document
                for document in vehicle.documents.all()
                if document.type in (DocumentType.OPERATING_AUTHORIZATION, DocumentType.OPERATING_PERMIT)
            ]
        if not documents:
            reasons.append(f"DOCUMENT_MISSING:{document_type}")
            continue
        latest = max(documents, key=lambda document: (document.expires_on, document.created_at))
        if latest.status == Status.REJECTED:
            reasons.append(f"DOCUMENT_REJECTED:{document_type}")
        elif latest.status != Status.ACTIVE:
            reasons.append(f"DOCUMENT_PENDING:{document_type}")
        elif latest.expires_on < today:
            reasons.append(f"DOCUMENT_EXPIRED:{document_type}")
    return reasons


def get_vehicle_compliance_reasons(vehicle, at=None):
    if vehicle.status != Status.ACTIVE:
        return ["VEHICLE_INACTIVE"]
    return get_vehicle_document_compliance_reasons(vehicle, at=at)


def get_driver_compliance_status(driver, *, for_vehicle_type=None, at=None):
    today = _as_date(at)
    if driver.status != Status.ACTIVE:
        return False
    valid_types = set(
        driver.documents.filter(status=Status.ACTIVE, expires_on__gte=today)
        .values_list("type", flat=True)
    )
    required = {DocumentType.IDENTITY_CARD}
    if for_vehicle_type == "TUK_TUK":
        required.add(DocumentType.CAPACITY_CERTIFICATE)
    return required.issubset(valid_types)


def get_driver_compliance_reasons(driver, *, for_vehicle_type=None, at=None):
    if driver.status != Status.ACTIVE:
        return ["DRIVER_INACTIVE"]
    return get_driver_document_compliance_reasons(
        driver,
        for_vehicle_type=for_vehicle_type,
        at=at,
    )


def get_driver_required_document_types(*, for_vehicle_type=None):
    required = {DocumentType.IDENTITY_CARD}
    if for_vehicle_type == VehicleType.TUK_TUK:
        required.add(DocumentType.CAPACITY_CERTIFICATE)
    return tuple(sorted(required))


def get_driver_document_compliance_reasons(driver, *, for_vehicle_type=None, at=None):
    today = _as_date(at)
    reasons = []
    for document_type in get_driver_required_document_types(
        for_vehicle_type=for_vehicle_type
    ):
        documents = [document for document in driver.documents.all() if document.type == document_type]
        if not documents:
            reasons.append(f"DOCUMENT_MISSING:{document_type}")
            continue
        latest = max(documents, key=lambda document: (document.expires_on, document.created_at))
        if latest.status == Status.REJECTED:
            reasons.append(f"DOCUMENT_REJECTED:{document_type}")
        elif latest.status != Status.ACTIVE:
            reasons.append(f"DOCUMENT_PENDING:{document_type}")
        elif latest.expires_on < today:
            reasons.append(f"DOCUMENT_EXPIRED:{document_type}")
    return reasons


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
        "user_id": str(driver.user_id) if driver.user_id else None,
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
    if get_compliance_status(vehicle, at=at) is not True:
        reasons.extend(
            reason
            for reason in get_vehicle_compliance_reasons(vehicle, at=at)
            if reason not in reasons
        )
    queryset = Assignment.objects.filter(vehicle=vehicle, driver=driver)
    active = (
        queryset.filter(starts_at__lte=moment)
        .filter(Q(ends_at__isnull=True) | Q(ends_at__gt=moment))
        .order_by("-starts_at", "-pk")
        .first()
    )
    if active is not None:
        if not get_driver_compliance_status(
            driver, for_vehicle_type=vehicle.type, at=at
        ):
            reasons.extend(
                reason
                for reason in get_driver_compliance_reasons(
                    driver, for_vehicle_type=vehicle.type, at=at
                )
                if reason not in reasons
            )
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
    for pk, owner_id, vehicle_id, driver_id, type in (
        Document.objects.filter(status__in=ACTIVE_DOCUMENT_STATUSES)
        .order_by("type", "pk")
        .values_list("pk", "owner_id", "vehicle_id", "driver_id", "type")
    ):
        target = (
            f"owner:{owner_id}" if owner_id else
            f"vehicle:{vehicle_id}" if vehicle_id else
            f"driver:{driver_id}"
        )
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
    for pk, user_id in Owner.objects.exclude(user__isnull=True).order_by("user_id", "pk").values_list(
        "pk", "user_id"
    ):
        owner_groups[user_id].append(str(pk))
    owners = [
        {"entity_type": "OWNER", "key": str(user_id), "ids": sorted(ids)}
        for user_id, ids in sorted(owner_groups.items())
        if len(ids) > 1
    ]
    driver_groups = defaultdict(list)
    for pk, user_id in Driver.objects.exclude(user__isnull=True).order_by("user_id", "pk").values_list(
        "pk", "user_id"
    ):
        driver_groups[user_id].append(str(pk))
    drivers = [
        {"entity_type": "DRIVER", "key": str(user_id), "ids": sorted(ids)}
        for user_id, ids in sorted(driver_groups.items())
        if len(ids) > 1
    ]
    profile_groups = defaultdict(list)
    for profile_type, queryset in (("OWNER", Owner.objects), ("DRIVER", Driver.objects)):
        for pk, cin in queryset.exclude(cin="").values_list("pk", "cin"):
            profile_groups[_cin_key(cin)].append((profile_type, str(pk)))
    profiles = [
        {
            "entity_type": "PROFILE",
            "key": cin,
            "ids": sorted(profile_id for _, profile_id in entries),
            "profile_types": sorted({profile_type for profile_type, _ in entries}),
        }
        for cin, entries in sorted(profile_groups.items())
        if len(entries) > 1
    ]
    return {
        "vehicles": vehicles,
        "documents": documents,
        "assignments": assignments,
        "owners": owners,
        "drivers": drivers,
        "profiles": profiles,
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
        .select_related("owner__user", "vehicle__owner__user", "driver__user")
        .order_by("expires_on", "pk")
    )


@transaction.atomic
def update_profile(*, actor, profile, **fields):
    role = get_user_role(actor)
    is_owner = isinstance(profile, Owner) and role == UserRole.OWNER
    is_driver = isinstance(profile, Driver) and role == UserRole.DRIVER
    self_service = (
        (is_owner and profile.user_id == actor.pk)
        or (is_driver and profile.user_id == actor.pk)
    )
    if role not in (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN) and not self_service:
        raise PermissionDenied()
    if self_service and set(fields) - {"first_name", "last_name", "phone"}:
        raise PermissionDenied("Seuls le prénom, le nom et le téléphone sont modifiables.")
    queryset = Owner.objects.all() if isinstance(profile, Owner) else Driver.objects.all()
    locked = queryset.select_for_update().filter(pk=profile.pk).first()
    if locked is None:
        raise NotFound()
    if "cin" in fields and _cin_key(fields["cin"]) != _cin_key(locked.cin):
        _check_profile_duplicates(fields["cin"], exclude=locked)
    if "photo" in fields:
        previous_photo = locked.photo.name
        fields["photo"] = _validate_profile_photo(fields["photo"])
    else:
        previous_photo = None
    for field, value in fields.items():
        if field not in {"first_name", "last_name", "phone", "cin", "address", "photo"}:
            raise ValidationError({field: ["Champ non autorisé."]})
        setattr(locked, field, value)
    with cleanup_failed_upload(locked.photo, previous_photo or ""):
        locked.save(update_fields=[*fields, "updated_at"])
    return locked


def deactivate_registry_object(*, obj, actor, reason):
    return validate_registry_object(
        obj=obj, actor=actor, decision=Decision.DEACTIVATE, reason=reason
    )


def _issued_document_policy(document_type):
    if settings.ISSUED_DOCUMENT_DEMO_MODE:
        return {
            "template_version": DEMO_TEMPLATE_VERSION,
            "is_demo": True,
            "expires_at": None,
        }

    template = CertificateTemplate.objects.filter(
        document_type=document_type,
        is_approved=True,
        is_active=True,
    ).first()
    if template is None:
        raise DependencyUnavailable(
            "Les règles municipales de délivrance ne sont pas configurées."
        )
    return {
        "template_version": template.version,
        "is_demo": False,
        "expires_at": timezone.now() + timedelta(days=template.validity_days),
    }


def _issued_document_target(*, document_type, driver_id, vehicle_id):
    if document_type == IssuedDocumentType.CAPACITY_CERTIFICATE:
        if driver_id is None or vehicle_id is not None:
            raise ValidationError(
                {"target": ["Un certificat de capacité exige uniquement driver_id."]}
            )
        driver = (
            Driver.objects.select_for_update(of=("self",))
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
            Vehicle.objects.select_for_update(of=("self",))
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


def _idempotency_key_hash(idempotency_key):
    if (
        not isinstance(idempotency_key, str)
        or not idempotency_key
        or len(idempotency_key) > MAX_IDEMPOTENCY_KEY_LENGTH
        or any(ord(character) < 33 or ord(character) > 126 for character in idempotency_key)
    ):
        raise ValidationError(
            {"Idempotency-Key": ["Une clé ASCII de 1 à 128 caractères est requise."]}
        )
    return hashlib.sha256(idempotency_key.encode()).hexdigest()


def _next_official_reference(*, document_type, issued_at):
    year = timezone.localtime(issued_at).year
    IssuedDocumentSequence.objects.get_or_create(
        document_type=document_type,
        year=year,
    )
    sequence = IssuedDocumentSequence.objects.select_for_update().get(
        document_type=document_type,
        year=year,
    )
    sequence.last_number += 1
    sequence.save(update_fields=("last_number",))
    prefix = {
        IssuedDocumentType.CAPACITY_CERTIFICATE: "CC",
        IssuedDocumentType.OPERATING_AUTHORIZATION: "AE",
    }[document_type]
    return f"{prefix}-{year:04d}-{sequence.last_number:06d}"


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
    _require_role(actor, (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN))
    if document_type not in IssuedDocumentType.values:
        raise ValidationError({"document_type": ["Type de document inconnu."]})
    key_hash = _idempotency_key_hash(idempotency_key)
    policy = _issued_document_policy(document_type)
    payload_hash = _document_payload_hash(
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
    reference_number = (
        f"DEMO-{document_id.hex.upper()}"
        if policy["is_demo"]
        else _next_official_reference(
            document_type=document_type,
            issued_at=approved_at,
        )
    )
    verification_id = uuid4()
    token = sign_issued_document_token(
        document_id=document_id,
        verification_id=verification_id,
        document_type=document_type,
        approved_at=approved_at,
    )
    document = IssuedDocument(
        id=document_id,
        reference_number=reference_number,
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
    _require_role(actor, (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN))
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


@transaction.atomic
def renew_issued_document(*, actor, document_id, idempotency_key):
    _require_role(actor, (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN))
    key_hash = _idempotency_key_hash(idempotency_key)
    document = (
        IssuedDocument.objects.select_for_update()
        .filter(pk=document_id)
        .first()
    )
    if document is None:
        raise NotFound()
    payload_hash = _document_payload_hash(
        document_type=document.document_type,
        driver_id=document.driver_id,
        vehicle_id=document.vehicle_id,
    )
    existing_renewal = IssuedDocument.objects.filter(renewed_from=document).first()
    if existing_renewal is not None:
        if (
            existing_renewal.idempotency_key_hash != key_hash
            or existing_renewal.payload_hash != payload_hash
        ):
            raise Conflict()
        return existing_renewal, False
    if document.is_demo or document.status != IssuedDocumentStatus.ISSUED:
        raise Conflict()

    revoke_issued_document(
        actor=actor,
        document_id=document.pk,
        reason="Titre remplacé lors d'un renouvellement.",
    )
    renewed, created = issue_issued_document(
        actor=actor,
        document_type=document.document_type,
        driver_id=document.driver_id,
        vehicle_id=document.vehicle_id,
        idempotency_key=idempotency_key,
    )
    renewed.renewed_from = document
    renewed.save(update_fields=("renewed_from", "updated_at"))
    return renewed, created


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
