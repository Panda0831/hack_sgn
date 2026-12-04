import hashlib
import json
import math
from datetime import UTC, timedelta
from uuid import UUID, uuid4

from django.conf import settings
from django.contrib.gis.geos import Point
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.models import UserRole
from apps.accounts.selectors import get_user_role
from apps.control import signing
from apps.control.models import Inspection, InspectionResult, QRCode, SubjectType
from apps.control.selectors import MUNICIPAL_ROLES
from apps.core.errors import Conflict
from apps.core.events import publish_event
from apps.registry.models import Assignment, Driver, Status, Vehicle
from apps.registry.services import get_compliance_status, verify_assignment

VERIFY_ROLES = (UserRole.POLICE, *MUNICIPAL_ROLES)
QR_READ_ROLES = (
    UserRole.OWNER,
    UserRole.DRIVER,
    *MUNICIPAL_ROLES,
)


def _require_role(actor, roles):
    if get_user_role(actor) not in roles:
        raise PermissionDenied()


def _subject(subject_type, subject_id, *, lock=False):
    if subject_type == SubjectType.VEHICLE:
        queryset = Vehicle.objects.select_related("owner")
    elif subject_type == SubjectType.DRIVER:
        queryset = Driver.objects.select_related("user")
    else:
        raise ValidationError({"subject_type": ["Type de sujet invalide."]})
    if lock:
        queryset = queryset.select_for_update(of=("self",))
    subject = queryset.filter(pk=subject_id).first()
    if subject is None:
        raise NotFound()
    return subject


def _subject_id(subject):
    return subject.pk


def _can_read_subject(actor, subject):
    role = get_user_role(actor)
    if role in MUNICIPAL_ROLES:
        return True
    if isinstance(subject, Vehicle):
        return role == UserRole.OWNER and subject.owner.user_id == actor.id
    if isinstance(subject, Driver):
        return role == UserRole.DRIVER and subject.user_id == actor.id
    return False


def _qr_subject(qr):
    return qr.vehicle if qr.subject_type == SubjectType.VEHICLE else qr.driver


def get_active_qr(*, actor, subject_type, subject_id):
    _require_role(actor, QR_READ_ROLES)
    subject = _subject(subject_type, subject_id)
    if not _can_read_subject(actor, subject):
        raise NotFound()
    qr = (
        QRCode.objects.select_related("vehicle", "driver")
        .filter(subject_type=subject_type, revoked_at__isnull=True)
        .filter(
            vehicle_id=subject.pk
            if subject_type == SubjectType.VEHICLE
            else None,
            driver_id=subject.pk
            if subject_type == SubjectType.DRIVER
            else None,
        )
        .first()
    )
    if qr is None:
        raise NotFound()
    return qr


@transaction.atomic
def issue_qr(*, actor, subject_type, subject_id):
    _require_role(actor, (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN))
    subject = _subject(subject_type, subject_id, lock=True)
    if subject.status != Status.ACTIVE:
        raise Conflict()

    target_filter = (
        {"vehicle": subject}
        if subject_type == SubjectType.VEHICLE
        else {"driver": subject}
    )
    if QRCode.objects.filter(revoked_at__isnull=True, **target_filter).exists():
        raise Conflict()

    qr_id = uuid4()
    issued_at = timezone.now()
    token = signing.sign_token(
        qr_id=qr_id,
        subject_id=_subject_id(subject),
        subject_type=subject_type,
        issued_at=issued_at,
    )
    try:
        qr = QRCode.objects.create(
            id=qr_id,
            subject_type=subject_type,
            vehicle=subject if subject_type == SubjectType.VEHICLE else None,
            driver=subject if subject_type == SubjectType.DRIVER else None,
            token=token,
            kid=signing.active_key().kid,
            issued_at=issued_at,
            issued_by=actor,
        )
    except IntegrityError as exc:
        raise Conflict() from exc

    publish_event(
        "qr.issued",
        payload={
            "qr_id": str(qr.pk),
            "subject_type": subject_type,
            "subject_id": str(_subject_id(subject)),
            "kid": qr.kid,
            "issued_at": qr.issued_at.isoformat(),
        },
    )
    return qr


@transaction.atomic
def issue_qr_if_missing(*, actor, subject_type, subject_id):
    """Create the post-approval QR only when no unrevoked QR already exists."""
    _require_role(actor, (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN))
    target_filter = {"vehicle_id": subject_id} if subject_type == SubjectType.VEHICLE else {"driver_id": subject_id}
    existing = QRCode.objects.filter(revoked_at__isnull=True, **target_filter).first()
    if existing is not None:
        return existing
    return issue_qr(actor=actor, subject_type=subject_type, subject_id=subject_id)


@transaction.atomic
def revoke_qr(*, actor, qr_id, reason):
    _require_role(actor, (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN))
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError({"reason": ["Un motif est obligatoire."]})
    qr = QRCode.objects.select_for_update().filter(pk=qr_id).first()
    if qr is None:
        raise NotFound()
    if qr.revoked_at is not None:
        return qr

    qr.revoked_at = timezone.now()
    qr.revoked_by = actor
    qr.revocation_reason = reason
    qr.save(update_fields=["revoked_at", "revoked_by", "revocation_reason"])
    publish_event(
        "qr.revoked",
        payload={
            "qr_id": str(qr.pk),
            "subject_type": qr.subject_type,
            "subject_id": str(qr.vehicle_id or qr.driver_id),
            "revoked_at": qr.revoked_at.isoformat(),
            "reason": reason,
        },
    )
    return qr


def _resolve_token(token, expected_type):
    payload = signing.verify_token(token)
    if payload.get("typ") != expected_type:
        raise signing.TokenError("WRONG_SUBJECT_TYPE")
    qr = (
        QRCode.objects.select_related("vehicle", "driver")
        .filter(pk=payload["jti"])
        .first()
    )
    if qr is None:
        raise signing.TokenError("UNKNOWN_QR")
    subject_id = qr.vehicle_id if expected_type == SubjectType.VEHICLE else qr.driver_id
    if str(subject_id) != str(payload["sub"]):
        raise signing.TokenError("UNKNOWN_QR")
    return qr


def _unique(values):
    return list(dict.fromkeys(values))


def _verify_tokens(vehicle_token, driver_token):
    reasons = []
    vehicle_qr = None
    driver_qr = None
    try:
        vehicle_qr = _resolve_token(vehicle_token, SubjectType.VEHICLE)
    except signing.TokenError as exc:
        reasons.append(exc.reason_code)
    try:
        driver_qr = _resolve_token(driver_token, SubjectType.DRIVER)
    except signing.TokenError as exc:
        reasons.append(exc.reason_code)

    if vehicle_qr is not None and vehicle_qr.revoked_at is not None:
        reasons.append("REVOKED_QR")
    if driver_qr is not None and driver_qr.revoked_at is not None:
        reasons.append("REVOKED_QR")

    vehicle = vehicle_qr.vehicle if vehicle_qr is not None else None
    driver = driver_qr.driver if driver_qr is not None else None

    if vehicle is None or driver is None:
        result = InspectionResult.UNKNOWN
    else:
        if vehicle.status != Status.ACTIVE:
            reasons.append("VEHICLE_INACTIVE")
        if driver.status != Status.ACTIVE:
            reasons.append("DRIVER_INACTIVE")

        compliance = get_compliance_status(vehicle)
        if compliance is None:
            reasons.append("COMPLIANCE_UNKNOWN")
        elif not compliance:
            reasons.append("VEHICLE_NOT_COMPLIANT")

        assignment = verify_assignment(vehicle_id=vehicle.pk, driver_id=driver.pk)
        if assignment["status"] == "UNKNOWN":
            reasons.append("RECORD_NOT_FOUND")
        elif assignment["status"] == "INVALID":
            reasons.append(assignment["reason_code"])

        reasons = _unique(reasons)
        result = (
            InspectionResult.NON_COMPLIANT
            if reasons
            else InspectionResult.COMPLIANT
        )

    reasons = _unique(reasons)
    return {
        "result": result,
        "vehicle_id": str(vehicle.pk) if vehicle is not None else None,
        "driver_id": str(driver.pk) if driver is not None else None,
        "reason_codes": reasons,
        "checked_at": timezone.now(),
        "vehicle_qr_id": str(vehicle_qr.pk) if vehicle_qr is not None else None,
        "driver_qr_id": str(driver_qr.pk) if driver_qr is not None else None,
    }


def verify_tokens(*, vehicle_token, driver_token):
    data = _verify_tokens(vehicle_token, driver_token)
    return {
        key: data[key]
        for key in ("result", "vehicle_id", "driver_id", "reason_codes", "checked_at")
    }


def _validate_location(location):
    if not isinstance(location, Point):
        raise ValidationError({"location": ["Un point GeoJSON est requis."]})
    longitude, latitude = location.x, location.y
    if not all(math.isfinite(value) for value in (longitude, latitude)):
        raise ValidationError({"location": ["Coordonnées non finies."]})
    if not -180 <= longitude <= 180 or not -90 <= latitude <= 90:
        raise ValidationError(
            {"location": ["Longitude entre -180 et 180, latitude entre -90 et 90."]}
        )
    if location.srid not in (None, 4326):
        raise ValidationError({"location": ["Le point doit être en SRID 4326."]})
    if location.srid is None:
        return Point(longitude, latitude, srid=4326)
    return location


def _payload_hash(*, client_id, vehicle_token, driver_token, inspected_at, location):
    payload = {
        "client_id": str(client_id),
        "vehicle_token": vehicle_token,
        "driver_token": driver_token,
        "inspected_at": inspected_at.astimezone(UTC).isoformat(),
        "location": [round(location.x, 6), round(location.y, 6)],
    }
    return hashlib.sha256(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


@transaction.atomic
def create_inspection(
    *,
    actor,
    client_id,
    vehicle_token,
    driver_token,
    inspected_at,
    location,
):
    _require_role(actor, (UserRole.POLICE,))
    if timezone.is_naive(inspected_at):
        inspected_at = inspected_at.replace(tzinfo=UTC)
    if inspected_at > timezone.now() + timedelta(
        seconds=getattr(settings, "CONTROL_INSPECTION_FUTURE_SKEW_SECONDS", 300)
    ):
        raise ValidationError(
            {"inspected_at": ["La date ne peut pas être dans le futur."]}
        )
    location = _validate_location(location)
    payload_hash = _payload_hash(
        client_id=client_id,
        vehicle_token=vehicle_token,
        driver_token=driver_token,
        inspected_at=inspected_at,
        location=location,
    )
    verification = _verify_tokens(vehicle_token, driver_token)

    existing = (
        Inspection.objects.select_for_update().filter(client_id=client_id).first()
    )
    if existing is not None:
        if existing.payload_hash == payload_hash:
            return existing, "DUPLICATE"
        raise Conflict()

    try:
        with transaction.atomic():
            inspection = Inspection.objects.create(
                client_id=client_id,
                vehicle_id=verification["vehicle_id"],
                driver_id=verification["driver_id"],
                vehicle_qr_id=verification["vehicle_qr_id"],
                driver_qr_id=verification["driver_qr_id"],
                agent=actor,
                inspected_at=inspected_at,
                location=location,
                result=verification["result"],
                reason_codes=verification["reason_codes"],
                payload_hash=payload_hash,
            )
    except IntegrityError:
        existing = Inspection.objects.filter(client_id=client_id).first()
        if existing is not None and existing.payload_hash == payload_hash:
            return existing, "DUPLICATE"
        raise Conflict()

    publish_event(
        "inspection.created",
        payload={
            "inspection_id": str(inspection.pk),
            "client_id": str(inspection.client_id),
            "agent_id": str(actor.pk),
            "result": inspection.result,
            "inspected_at": inspection.inspected_at.isoformat(),
        },
    )
    return inspection, "ACCEPTED"


def _first_error_code(errors):
    if isinstance(errors, dict):
        for field, value in errors.items():
            if field == "non_field_errors":
                continue
            if isinstance(value, dict):
                return _first_error_code(value)
            return field
    if isinstance(errors, (list, tuple)) and errors:
        return str(errors[0])
    return "VALIDATION_ERROR"


def _safe_uuid(value):
    try:
        return str(UUID(str(value)))
    except (TypeError, ValueError):
        return None


def sync_push(*, actor, items):
    _require_role(actor, (UserRole.POLICE,))
    from apps.control.serializers import InspectionCreateSerializer

    results = []
    for raw in items:
        client_id = _safe_uuid(raw.get("client_id")) if isinstance(raw, dict) else None
        serializer = InspectionCreateSerializer(data=raw)
        if not serializer.is_valid():
            results.append(
                {
                    "client_id": client_id,
                    "status": "REJECTED",
                    "inspection_id": None,
                    "reason_code": _first_error_code(serializer.errors),
                }
            )
            continue
        try:
            inspection, status = create_inspection(
                actor=actor, **serializer.validated_data
            )
        except Conflict:
            results.append(
                {
                    "client_id": client_id,
                    "status": "CONFLICT",
                    "inspection_id": None,
                    "reason_code": "CLIENT_ID_CONFLICT",
                }
            )
        except ValidationError as exc:
            results.append(
                {
                    "client_id": client_id,
                    "status": "REJECTED",
                    "inspection_id": None,
                    "reason_code": _first_error_code(exc.detail),
                }
            )
        else:
            results.append(
                {
                    "client_id": str(inspection.client_id),
                    "status": status,
                    "inspection_id": str(inspection.pk),
                    "reason_code": None,
                }
            )
    return results


def sync_pull(*, actor):
    _require_role(actor, (UserRole.POLICE,))
    vehicles = []
    for vehicle in (
        Vehicle.objects.select_related("owner")
        .prefetch_related("documents")
        .order_by("id")
    ):
        vehicles.append(
            {
                "id": str(vehicle.pk),
                "registration_number": vehicle.registration_number,
                "type": vehicle.type,
                "owner_id": str(vehicle.owner_id),
                "status": vehicle.status,
                "is_compliant": get_compliance_status(vehicle),
            }
        )

    drivers = [
        {
            "id": str(driver.pk),
            "user_id": str(driver.user_id),
            "status": driver.status,
        }
        for driver in Driver.objects.order_by("id")
    ]

    assignments = [
        {
            "id": str(assignment.pk),
            "vehicle_id": str(assignment.vehicle_id),
            "driver_id": str(assignment.driver_id),
            "starts_at": assignment.starts_at,
            "ends_at": assignment.ends_at,
        }
        for assignment in Assignment.objects.order_by("id")
    ]

    revoked_qr_ids = [
        str(pk)
        for pk in QRCode.objects.filter(revoked_at__isnull=False)
        .order_by("id")
        .values_list("id", flat=True)
    ]

    return {
        "snapshot_at": timezone.now(),
        "vehicles": vehicles,
        "drivers": drivers,
        "assignments": assignments,
        "revoked_qr_ids": revoked_qr_ids,
        "public_keys": signing.public_keys(),
        "max_age_seconds": int(
            getattr(settings, "CONTROL_SYNC_MAX_AGE_SECONDS", 86400)
        ),
    }
