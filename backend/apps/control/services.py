import hashlib
import json
import math
from datetime import UTC, timedelta
from uuid import UUID, uuid4

from django.conf import settings
from django.contrib.gis.geos import Point
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.models import User, UserRole
from apps.accounts.selectors import get_user_role
from apps.control import signing
from apps.control.models import (
    AuthorityReport,
    AuthorityReportAudit,
    AuthorityReportDecision,
    AuthorityReportEvidence,
    AuthorityReportStatus,
    Inspection,
    InspectionResult,
    QRCode,
    ReportReason,
    ReportTargetType,
    SubjectType,
)
from apps.control.selectors import MUNICIPAL_ROLES, authority_reports_for
from apps.core.errors import Conflict
from apps.core.events import publish_event
from apps.notifications.models import NotificationType
from apps.notifications.services import create_notification
from apps.registry.models import Assignment, Document, Driver, Owner, Status, Vehicle
from apps.registry.services import get_compliance_status
from apps.registry.storage import (
    cleanup_failed_upload,
    private_storage,
    validate_upload,
)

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


def verify_public_qr(*, token, expected_type):
    try:
        qr = _resolve_token(token, expected_type)
    except signing.TokenError:
        return {
            "subject_type": expected_type,
            "valid": False,
            "status": "INVALID",
            "name": None,
            "photo_url": None,
            "registration_number": None,
            "vehicle_type": None,
            "is_compliant": None,
        }

    subject = _qr_subject(qr)
    if qr.revoked_at is not None:
        verification_status = "REVOKED"
    elif subject.status != Status.ACTIVE:
        verification_status = "INACTIVE"
    else:
        verification_status = "VALID"

    result = {
        "subject_type": expected_type,
        "valid": verification_status == "VALID",
        "status": verification_status,
        "name": None,
        "photo_url": None,
        "registration_number": None,
        "vehicle_type": None,
        "is_compliant": None,
    }
    if expected_type == SubjectType.DRIVER:
        result["name"] = " ".join(
            value for value in (subject.first_name.strip(), subject.last_name.strip()) if value
        ) or "Chauffeur enregistré"
        if subject.photo:
            result["photo_url"] = f"/api/v1/qr/public/drivers/{token}/photo/"
    else:
        result["registration_number"] = subject.registration_number
        result["vehicle_type"] = subject.type
        result["is_compliant"] = get_compliance_status(subject)
    return result


def get_public_qr_photo(*, token, expected_type):
    try:
        qr = _resolve_token(token, expected_type)
    except signing.TokenError:
        raise NotFound()
    subject = _qr_subject(qr)
    if (
        expected_type != SubjectType.DRIVER
        or qr.revoked_at is not None
        or subject.status != Status.ACTIVE
        or not subject.photo
    ):
        raise NotFound()
    return subject.photo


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


def _report_target(target_type, target_id):
    target_models = {
        ReportTargetType.VEHICLE: ("vehicle", Vehicle),
        ReportTargetType.DRIVER: ("driver", Driver),
        ReportTargetType.OWNER: ("owner", Owner),
        ReportTargetType.DOCUMENT: ("document", Document),
        ReportTargetType.ASSIGNMENT: ("assignment", Assignment),
    }
    target = target_models.get(target_type)
    if target is None:
        raise ValidationError({"target_type": ["Type de cible invalide."]})
    field, model = target
    instance = model.objects.filter(pk=target_id).first()
    if instance is None:
        raise NotFound()
    return {field: instance}


def _report_evidence_hashes(files):
    if len(files) > 3:
        raise ValidationError({"files": ["Trois preuves au maximum sont autorisées."]})
    hashes = []
    for uploaded_file in files:
        try:
            validate_upload(uploaded_file)
        except DjangoValidationError as error:
            raise ValidationError({"files": error.messages}) from error
        digest = hashlib.sha256()
        for chunk in uploaded_file.chunks():
            digest.update(chunk)
        uploaded_file.seek(0)
        hashes.append(digest.hexdigest())
    return hashes


def _store_report_evidence(*, report, actor, files, hashes):
    existing_hashes = set(
        report.evidence.values_list("checksum_sha256", flat=True)
    )
    new_files = [
        (uploaded_file, checksum)
        for uploaded_file, checksum in zip(files, hashes, strict=True)
        if checksum not in existing_hashes
    ]
    if report.evidence.count() + len(new_files) > 3:
        raise ValidationError({"files": ["Trois preuves au maximum sont autorisées."]})

    stored_names = []
    try:
        for uploaded_file, checksum in new_files:
            evidence = AuthorityReportEvidence(
                report=report,
                file=uploaded_file,
                checksum_sha256=checksum,
                uploaded_by=actor,
            )
            with cleanup_failed_upload(evidence.file):
                evidence.save()
            stored_names.append(evidence.file.name)
    except Exception:
        for name in stored_names:
            private_storage.delete(name)
        raise
    return len(new_files)


def _authority_report_payload_hash(
    *, client_id, target_type, target_id, reason_code, description, location,
    inspection_id, evidence_hashes,
):
    payload = {
        "client_id": str(client_id),
        "target_type": target_type,
        "target_id": str(target_id),
        "reason_code": reason_code,
        "description": description,
        "location": [round(location.x, 6), round(location.y, 6)],
        "inspection_id": str(inspection_id) if inspection_id else None,
        "evidence_sha256": evidence_hashes,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _notify_authority_report(report, recipients, *, action, message):
    for recipient in {user.pk: user for user in recipients if user and user.is_active}.values():
        create_notification(
            recipient=recipient,
            notification_type=(
                NotificationType.AUTHORITY_REPORT_RECEIVED
                if action == "submitted"
                else NotificationType.AUTHORITY_REPORT_UPDATED
            ),
            message=message,
            reference_id=report.pk,
            deduplication_key=f"authority-report:{report.pk}:{action}:{recipient.pk}",
        )


def _authority_report_holders(report):
    users = []
    if report.vehicle_id:
        users.append(report.vehicle.owner.user)
    if report.driver_id:
        users.append(report.driver.user)
    if report.owner_id:
        users.append(report.owner.user)
    if report.document_id:
        document = report.document
        if document.vehicle_id:
            users.append(document.vehicle.owner.user)
        if document.driver_id:
            users.append(document.driver.user)
    if report.assignment_id:
        assignment = report.assignment
        users.extend((assignment.vehicle.owner.user, assignment.driver.user))
    return users


@transaction.atomic
def create_authority_report(
    *, actor, client_id, target_type, target_id, reason_code, description,
    location, inspection_id=None, evidence=None,
):
    _require_role(actor, (UserRole.POLICE,))
    if reason_code not in ReportReason.values:
        raise ValidationError({"reason_code": ["Motif de signalement invalide."]})
    description = (description or "").strip()
    if not description:
        raise ValidationError({"description": ["Une description est obligatoire."]})
    location = _validate_location(location)
    evidence = list(evidence or [])
    evidence_hashes = _report_evidence_hashes(evidence)
    target_fields = _report_target(target_type, target_id)
    inspection = None
    if inspection_id is not None:
        inspection = Inspection.objects.filter(
            pk=inspection_id,
            agent=actor,
        ).first()
        if inspection is None:
            raise NotFound()
    payload_hash = _authority_report_payload_hash(
        client_id=client_id,
        target_type=target_type,
        target_id=target_id,
        reason_code=reason_code,
        description=description,
        location=location,
        inspection_id=inspection.pk if inspection else None,
        evidence_hashes=evidence_hashes,
    )
    existing = AuthorityReport.objects.select_for_update().filter(
        client_id=client_id
    ).first()
    if existing is not None:
        if existing.reporter_id == actor.pk and existing.payload_hash == payload_hash:
            return existing, "DUPLICATE"
        raise Conflict()

    try:
        with transaction.atomic():
            report = AuthorityReport.objects.create(
                client_id=client_id,
                reporter=actor,
                target_type=target_type,
                reason_code=reason_code,
                description=description,
                location=location,
                payload_hash=payload_hash,
                inspection=inspection,
                **target_fields,
            )
    except IntegrityError as error:
        existing = AuthorityReport.objects.filter(client_id=client_id).first()
        if (
            existing is not None
            and existing.reporter_id == actor.pk
            and existing.payload_hash == payload_hash
        ):
            return existing, "DUPLICATE"
        raise Conflict() from error

    AuthorityReportAudit.objects.create(
        report=report,
        action=AuthorityReportStatus.SUBMITTED,
        actor=actor,
    )
    _store_report_evidence(
        report=report,
        actor=actor,
        files=evidence,
        hashes=evidence_hashes,
    )
    _notify_authority_report(
        report,
        User.objects.filter(is_active=True, role__in=MUNICIPAL_ROLES),
        action="submitted",
        message="Un nouveau signalement nécessite un examen humain.",
    )
    return report, "ACCEPTED"


@transaction.atomic
def add_authority_report_evidence(*, actor, report_id, files):
    _require_role(actor, (UserRole.POLICE,))
    report = AuthorityReport.objects.select_for_update().filter(
        pk=report_id,
        reporter=actor,
        status__in=(
            AuthorityReportStatus.SUBMITTED,
            AuthorityReportStatus.IN_REVIEW,
        ),
    ).first()
    if report is None:
        raise NotFound()
    files = list(files)
    hashes = _report_evidence_hashes(files)
    created_count = _store_report_evidence(
        report=report,
        actor=actor,
        files=files,
        hashes=hashes,
    )
    return report, created_count


def list_authority_report_evidence(*, actor, report_id):
    _require_role(actor, MUNICIPAL_ROLES)
    report = authority_reports_for(actor).filter(pk=report_id).first()
    if report is None:
        raise NotFound()
    return list(report.evidence.order_by("created_at", "id"))


def get_authority_report_evidence(*, actor, report_id, evidence_id):
    _require_role(actor, MUNICIPAL_ROLES)
    report = authority_reports_for(actor).filter(pk=report_id).first()
    if report is None:
        raise NotFound()
    evidence = report.evidence.filter(pk=evidence_id).first()
    if evidence is None:
        raise NotFound()
    return evidence


@transaction.atomic
def take_authority_report(*, actor, report_id):
    _require_role(actor, MUNICIPAL_ROLES)
    report = AuthorityReport.objects.select_for_update().filter(pk=report_id).first()
    if report is None:
        raise NotFound()
    if (
        report.status == AuthorityReportStatus.IN_REVIEW
        and report.assigned_to_id == actor.pk
    ):
        return report
    if report.status != AuthorityReportStatus.SUBMITTED:
        raise Conflict()
    report.status = AuthorityReportStatus.IN_REVIEW
    report.assigned_to = actor
    report.save(update_fields=("status", "assigned_to", "updated_at"))
    AuthorityReportAudit.objects.create(
        report=report,
        action=AuthorityReportStatus.IN_REVIEW,
        actor=actor,
    )
    _notify_authority_report(
        report,
        (report.reporter,),
        action="taken",
        message="Votre signalement a été pris en charge par la mairie.",
    )
    return report


@transaction.atomic
def decide_authority_report(*, actor, report_id, decision, reason):
    _require_role(actor, MUNICIPAL_ROLES)
    reason = (reason or "").strip()
    if decision not in AuthorityReportDecision.values:
        raise ValidationError({"decision": ["Décision invalide."]})
    if not reason:
        raise ValidationError({"reason": ["Un motif de décision est obligatoire."]})
    report = AuthorityReport.objects.select_for_update().filter(pk=report_id).first()
    if report is None:
        raise NotFound()
    if (
        report.status != AuthorityReportStatus.IN_REVIEW
        or report.assigned_to_id != actor.pk
    ):
        raise Conflict()
    report.decision = decision
    report.status = (
        AuthorityReportStatus.CONFIRMED
        if decision == AuthorityReportDecision.CONFIRM
        else AuthorityReportStatus.CLASSIFIED
    )
    report.decision_reason = reason
    report.decided_by = actor
    report.decided_at = timezone.now()
    report.save(
        update_fields=(
            "decision",
            "status",
            "decision_reason",
            "decided_by",
            "decided_at",
            "updated_at",
        )
    )
    AuthorityReportAudit.objects.create(
        report=report,
        action=report.status,
        actor=actor,
        reason=reason,
    )
    _notify_authority_report(
        report,
        (report.reporter,),
        action="decided-reporter",
        message="La mairie a statué sur votre signalement.",
    )
    _notify_authority_report(
        report,
        _authority_report_holders(report),
        action="decided-holder",
        message="La mairie a terminé l’examen d’un signalement concernant votre dossier.",
    )
    return report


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


def sync_push_reports(*, actor, reports):
    _require_role(actor, (UserRole.POLICE,))
    from apps.control.serializers import AuthorityReportCreateSerializer

    results = []
    for raw in reports:
        client_id = _safe_uuid(raw.get("client_id")) if isinstance(raw, dict) else None
        serializer = AuthorityReportCreateSerializer(data=raw)
        if not serializer.is_valid():
            results.append(
                {
                    "client_id": client_id,
                    "status": "REJECTED",
                    "report_id": None,
                    "reason_code": _first_error_code(serializer.errors),
                }
            )
            continue
        try:
            report, result = create_authority_report(
                actor=actor,
                **serializer.validated_data,
            )
        except Conflict:
            results.append(
                {
                    "client_id": client_id,
                    "status": "CONFLICT",
                    "report_id": None,
                    "reason_code": "CLIENT_ID_CONFLICT",
                }
            )
        except NotFound:
            results.append(
                {
                    "client_id": client_id,
                    "status": "REJECTED",
                    "report_id": None,
                    "reason_code": "TARGET_NOT_FOUND",
                }
            )
        except ValidationError as error:
            results.append(
                {
                    "client_id": client_id,
                    "status": "REJECTED",
                    "report_id": None,
                    "reason_code": _first_error_code(error.detail),
                }
            )
        else:
            results.append(
                {
                    "client_id": str(report.client_id),
                    "status": result,
                    "report_id": str(report.pk),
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
