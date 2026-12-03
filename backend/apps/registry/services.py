import re
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.models import UserRole
from apps.accounts.selectors import get_user_role
from apps.core.errors import Conflict
from apps.registry.events import emit_assignment_created, emit_validation
from apps.registry.models import (
    Assignment,
    Decision,
    Document,
    DocumentType,
    Driver,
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
    if not documents:
        return None
    if vehicle.status != Status.ACTIVE:
        return False
    today = _as_date(at)
    active = [document for document in documents if document.status == Status.ACTIVE]
    if any(document.expires_on < today for document in active):
        return False
    if not any(
        document.type == DocumentType.OPERATING_PERMIT for document in active
    ):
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
