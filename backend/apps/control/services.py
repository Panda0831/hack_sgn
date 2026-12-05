import hashlib
import json
import logging
import math
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from django.conf import settings
from django.contrib.gis.geos import Point
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.models import User, UserRole
from apps.accounts.selectors import get_user_role
from apps.control import signing
from apps.control.models import (
    AuthorityReport,
    AuthorityReportAnalysisStatus,
    AuthorityReportAudit,
    AuthorityReportDecision,
    AuthorityReportEvidence,
    AuthorityReportStatus,
    FraudSeverity,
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
from apps.mobility.models import Shift
from apps.notifications.models import NotificationType
from apps.notifications.services import create_notification
from apps.registry.models import Assignment, Document, Driver, Owner, Status, Vehicle
from apps.registry.services import (
    find_duplicate_records,
    get_compliance_status,
    get_driver_document_compliance_reasons,
    get_vehicle_compliance_reasons,
)
from apps.registry.storage import (
    cleanup_failed_upload,
    private_storage,
    validate_upload,
)

logger = logging.getLogger(__name__)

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
    checked_at = timezone.now()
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
        if get_driver_document_compliance_reasons(
            driver,
            for_vehicle_type=vehicle.type,
            at=timezone.localdate(checked_at),
        ):
            reasons.append("DRIVER_NOT_COMPLIANT")
        if not _active_assignment_exists(
            vehicle=vehicle,
            driver=driver,
            observed_at=checked_at,
        ):
            reasons.append("NO_ACTIVE_ASSIGNMENT")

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
        "checked_at": checked_at,
        "vehicle_qr_id": str(vehicle_qr.pk) if vehicle_qr is not None else None,
        "driver_qr_id": str(driver_qr.pk) if driver_qr is not None else None,
    }


def verify_tokens(*, vehicle_token, driver_token):
    data = _verify_tokens(vehicle_token, driver_token)
    return {
        key: data[key]
        for key in ("result", "vehicle_id", "driver_id", "reason_codes", "checked_at")
    }


FRAUD_QR_WINDOW = timedelta(minutes=5)
FRAUD_QR_DISTANCE_METERS = 1000
FRAUD_SEVERITY_ORDER = {
    FraudSeverity.NONE: 0,
    FraudSeverity.LOW: 1,
    FraudSeverity.MEDIUM: 2,
    FraudSeverity.HIGH: 3,
    FraudSeverity.CRITICAL: 4,
}


def _distance_meters(first, second):
    earth_radius = 6_371_000
    lat1, lat2 = math.radians(first.y), math.radians(second.y)
    delta_lat = lat2 - lat1
    delta_lon = math.radians(second.x - first.x)
    value = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    )
    return 2 * earth_radius * math.asin(min(1, math.sqrt(value)))


def _active_assignment_exists(*, vehicle, driver, observed_at):
    return Assignment.objects.filter(
        vehicle=vehicle,
        driver=driver,
        starts_at__lte=observed_at,
    ).filter(Q(ends_at__isnull=True) | Q(ends_at__gt=observed_at)).exists()


def _fraud_qr_reuse(*, vehicle, driver, location, observed_at):
    if location is None or (vehicle is None and driver is None):
        return []
    qr_ids = []
    if vehicle is not None:
        qr_ids.extend(QRCode.objects.filter(vehicle=vehicle).values_list("pk", flat=True))
    if driver is not None:
        qr_ids.extend(QRCode.objects.filter(driver=driver).values_list("pk", flat=True))
    if not qr_ids:
        return []
    inspections = Inspection.objects.filter(
        inspected_at__gte=observed_at - FRAUD_QR_WINDOW,
        inspected_at__lte=observed_at + FRAUD_QR_WINDOW,
        location__isnull=False,
    ).filter(
        Q(vehicle_qr_id__in=qr_ids) | Q(driver_qr_id__in=qr_ids)
    )
    candidates = []
    for inspection in inspections:
        seconds_apart = abs((observed_at - inspection.inspected_at).total_seconds())
        distance = _distance_meters(location, inspection.location)
        if seconds_apart <= FRAUD_QR_WINDOW.total_seconds() and distance >= FRAUD_QR_DISTANCE_METERS:
            candidates.append(
                {
                    "minutes_apart": round(seconds_apart / 60, 1),
                    "distance_meters": round(distance),
                }
            )
    return candidates[:5]


def collect_fraud_evidence(
    *,
    vehicle_id=None,
    driver_id=None,
    vehicle_token=None,
    driver_token=None,
    location=None,
    observed_at=None,
):
    qr_reasons = []
    if vehicle_token is not None and driver_token is not None:
        verification = _verify_tokens(vehicle_token, driver_token)
        vehicle_id = verification["vehicle_id"]
        driver_id = verification["driver_id"]
        qr_reasons = verification["reason_codes"]
    vehicle = (
        Vehicle.objects.select_related("owner").filter(pk=vehicle_id).first()
        if vehicle_id
        else None
    )
    driver = (
        Driver.objects.filter(pk=driver_id).first()
        if driver_id
        else None
    )
    if vehicle_id and vehicle is None or driver_id and driver is None:
        raise NotFound()
    observed_at = observed_at or timezone.now()
    if timezone.is_naive(observed_at):
        observed_at = timezone.make_aware(observed_at)
    if location is not None:
        location = _validate_location(location)
    today = timezone.localdate(observed_at)
    findings = []

    def add_finding(code, severity, title, detail):
        findings.append(
            {
                "code": code,
                "severity": severity,
                "title": title,
                "detail": detail,
            }
        )

    if qr_reasons:
        add_finding(
            "QR_INTEGRITY",
            FraudSeverity.HIGH,
            "QR à vérifier",
            "Un ou plusieurs QR n’ont pas pu être confirmés : "
            + ", ".join(qr_reasons[:5])
            + ".",
        )

    vehicle_reasons = get_vehicle_compliance_reasons(vehicle, at=today) if vehicle else []
    driver_reasons = (
        get_driver_document_compliance_reasons(
            driver,
            for_vehicle_type=vehicle.type if vehicle else None,
            at=today,
        )
        if driver
        else []
    )
    active_assignment = (
        _active_assignment_exists(
            vehicle=vehicle,
            driver=driver,
            observed_at=observed_at,
        )
        if vehicle and driver
        else None
    )
    if vehicle_reasons or driver_reasons:
        add_finding(
            "DOCUMENT_COMPLIANCE",
            FraudSeverity.MEDIUM,
            "Pièces à vérifier",
            "Le registre signale des pièces manquantes, expirées, en attente ou rejetées. "
            "Une non-conformité administrative n’établit pas une fraude.",
        )
    if active_assignment is False:
        add_finding(
            "ASSOCIATION_MISMATCH",
            FraudSeverity.MEDIUM,
            "Association chauffeur-véhicule à vérifier",
            "Aucune affectation active entre ce chauffeur et ce véhicule à l’heure du contrôle.",
        )

    duplicate_groups = find_duplicate_records()
    relevant_profile_ids = {
        str(profile_id)
        for profile_id in (
            driver.pk if driver else None,
            vehicle.owner_id if vehicle else None,
        )
        if profile_id
    }
    if any(
        relevant_profile_ids.intersection(group["ids"])
        for group in duplicate_groups["profiles"]
    ):
        add_finding(
            "DUPLICATE_CIN",
            FraudSeverity.HIGH,
            "Identité potentiellement dupliquée",
            "Le registre associe un même identifiant d’identité à plusieurs profils.",
        )
    if vehicle and any(
        str(vehicle.pk) in group["ids"] for group in duplicate_groups["vehicles"]
    ):
        add_finding(
            "DUPLICATE_VEHICLE_NUMBER",
            FraudSeverity.HIGH,
            "Numéro de véhicule potentiellement dupliqué",
            "Le registre contient plusieurs véhicules avec un numéro normalisé identique.",
        )

    target_keys = set()
    if vehicle:
        target_keys.update((f"vehicle:{vehicle.pk}", f"owner:{vehicle.owner_id}"))
    if driver:
        target_keys.add(f"driver:{driver.pk}")
    if any(
        group["key"].rsplit(":", 1)[0] in target_keys
        for group in duplicate_groups["documents"]
    ):
        add_finding(
            "REPEATED_DOCUMENT_TYPE",
            FraudSeverity.LOW,
            "Plusieurs pièces du même type",
            "Le dossier contient plusieurs pièces actives ou en attente du même type ; "
            "vérifier leur période et leur référence.",
        )

    documents = Document.objects.filter(status__in=(Status.ACTIVE, Status.PENDING))
    target_filter = Q()
    if vehicle:
        target_filter |= Q(vehicle=vehicle) | Q(owner_id=vehicle.owner_id)
    if driver:
        target_filter |= Q(driver=driver)
    if vehicle or driver:
        documents = documents.filter(target_filter)
    document_ids = list(documents.values_list("pk", flat=True))
    checksums = set(
        documents.exclude(file_checksum_sha256="")
        .values_list("file_checksum_sha256", flat=True)
    )
    reused_document_count = (
        Document.objects.filter(
            status__in=(Status.ACTIVE, Status.PENDING),
            file_checksum_sha256__in=checksums,
        )
        .exclude(pk__in=document_ids)
        .count()
        if checksums
        else 0
    )
    if reused_document_count:
        add_finding(
            "REUSED_DOCUMENT_FILE",
            FraudSeverity.HIGH,
            "Fichier administratif identique sur plusieurs dossiers",
            "Au moins un fichier a la même empreinte numérique qu’une pièce d’un autre dossier. "
            "Comparer les originaux avant toute conclusion.",
        )

    if vehicle and driver and any(
        group["key"] == f"{vehicle.pk}:{driver.pk}"
        for group in duplicate_groups["assignments"]
    ):
        add_finding(
            "OVERLAPPING_ASSIGNMENT",
            FraudSeverity.MEDIUM,
            "Périodes d’affectation qui se chevauchent",
            "Le registre contient des affectations qui se chevauchent pour cette paire.",
        )

    shift_query = Shift.objects.filter(overlap_detected=True)
    if driver:
        shift_query = shift_query.filter(assignment__driver=driver)
    if vehicle:
        shift_query = shift_query.filter(assignment__vehicle=vehicle)
    shift_overlap_count = shift_query.count()
    if shift_overlap_count:
        add_finding(
            "SMART_RELEVE_OVERLAP",
            FraudSeverity.MEDIUM,
            "Chevauchement Smart Relève",
            f"{shift_overlap_count} chevauchement(s) de relève signalé(s) pour ce dossier.",
        )

    qr_reuse = _fraud_qr_reuse(
        vehicle=vehicle,
        driver=driver,
        location=location,
        observed_at=observed_at,
    )
    if qr_reuse:
        add_finding(
            "POSSIBLE_QR_COPY",
            FraudSeverity.HIGH,
            "Réutilisation géographique du QR à examiner",
            "Le même QR apparaît dans des contrôles rapprochés mais éloignés géographiquement. "
            "Cette alerte est une suspicion, pas une preuve de copie.",
        )

    severity = max(
        (finding["severity"] for finding in findings),
        key=lambda value: FRAUD_SEVERITY_ORDER[value],
        default=FraudSeverity.NONE,
    )
    evidence = {
        "vehicle_id": str(vehicle.pk) if vehicle else None,
        "driver_id": str(driver.pk) if driver else None,
        "vehicle": (
            {
                "registration_number": vehicle.registration_number,
                "type": vehicle.type,
                "status": vehicle.status,
                "is_compliant": not vehicle_reasons and vehicle.status == Status.ACTIVE,
                "compliance_reasons": vehicle_reasons,
            }
            if vehicle
            else None
        ),
        "driver": (
            {
                "status": driver.status,
                "is_compliant": not driver_reasons and driver.status == Status.ACTIVE,
                "compliance_reasons": driver_reasons,
            }
            if driver
            else None
        ),
        "association_active": active_assignment,
        "qr_reuse_candidates": qr_reuse,
        "reused_document_file_count": reused_document_count,
        "smart_releve_overlap_count": shift_overlap_count,
        "findings": findings,
        "severity": severity,
    }
    return evidence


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
    inspection_id, context_vehicle_id, context_driver_id, observed_at,
    fraud_run_id, evidence_hashes,
):
    payload = {
        "client_id": str(client_id),
        "target_type": target_type,
        "target_id": str(target_id),
        "reason_code": reason_code,
        "description": description,
        "location": [round(location.x, 6), round(location.y, 6)],
        "inspection_id": str(inspection_id) if inspection_id else None,
        "context_vehicle_id": str(context_vehicle_id) if context_vehicle_id else None,
        "context_driver_id": str(context_driver_id) if context_driver_id else None,
        "observed_at": (
            observed_at.astimezone(UTC).isoformat() if observed_at else None
        ),
        "fraud_run_id": str(fraud_run_id) if fraud_run_id else None,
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
    location, inspection_id=None, context_vehicle_id=None, context_driver_id=None,
    observed_at=None, fraud_run_id=None, evidence=None,
):
    _require_role(actor, (UserRole.POLICE,))
    if reason_code not in ReportReason.values:
        raise ValidationError({"reason_code": ["Motif de signalement invalide."]})
    description = (description or "").strip()
    if not description:
        raise ValidationError({"description": ["Une description est obligatoire."]})
    location = _validate_location(location)
    observed_at_supplied = observed_at is not None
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
    context_vehicle = (
        Vehicle.objects.filter(pk=context_vehicle_id).first()
        if context_vehicle_id
        else None
    )
    context_driver = (
        Driver.objects.filter(pk=context_driver_id).first()
        if context_driver_id
        else None
    )
    if context_vehicle_id and context_vehicle is None:
        raise NotFound()
    if context_driver_id and context_driver is None:
        raise NotFound()
    if inspection is not None:
        context_vehicle = context_vehicle or inspection.vehicle
        context_driver = context_driver or inspection.driver
    if target_type == ReportTargetType.VEHICLE:
        context_vehicle = context_vehicle or target_fields["vehicle"]
    elif target_type == ReportTargetType.DRIVER:
        context_driver = context_driver or target_fields["driver"]
    if (
        target_type == ReportTargetType.VEHICLE
        and context_vehicle.pk != target_fields["vehicle"].pk
    ) or (
        target_type == ReportTargetType.DRIVER
        and context_driver.pk != target_fields["driver"].pk
    ):
        raise ValidationError(
            {"target_id": ["La cible doit correspondre au QR contrôlé."]}
        )
    fraud_run = None
    if fraud_run_id is not None:
        from apps.ai_agents.models import AgentName, AgentRun, AgentRunStatus

        fraud_run = AgentRun.objects.filter(
            pk=fraud_run_id,
            user=actor,
            agent=AgentName.FRAUD,
            status=AgentRunStatus.SUCCEEDED,
        ).first()
        if fraud_run is None:
            raise NotFound()
        request_data = fraud_run.request_data
        run_vehicle_id = request_data.get("vehicle_id")
        run_driver_id = request_data.get("driver_id")
        if not run_vehicle_id and not run_driver_id:
            raise ValidationError(
                {"fraud_run_id": ["L’analyse ne correspond pas à un contrôle QR."]}
            )
        if (
            (context_vehicle and str(context_vehicle.pk) != str(run_vehicle_id))
            or (context_driver and str(context_driver.pk) != str(run_driver_id))
        ):
            raise ValidationError(
                {"fraud_run_id": ["L’analyse concerne une autre cible."]}
            )
        context_vehicle = context_vehicle or (
            Vehicle.objects.filter(pk=run_vehicle_id).first()
            if run_vehicle_id
            else None
        )
        context_driver = context_driver or (
            Driver.objects.filter(pk=run_driver_id).first()
            if run_driver_id
            else None
        )
        if (
            target_type == ReportTargetType.VEHICLE
            and context_vehicle.pk != target_fields["vehicle"].pk
        ) or (
            target_type == ReportTargetType.DRIVER
            and context_driver.pk != target_fields["driver"].pk
        ):
            raise ValidationError(
                {"fraud_run_id": ["L’analyse ne correspond pas à la cible du signalement."]}
            )
        if observed_at is None and request_data.get("observed_at"):
            observed_at = datetime.fromisoformat(request_data["observed_at"])

    observed_at = observed_at or (
        inspection.inspected_at if inspection is not None else timezone.now()
    )
    if timezone.is_naive(observed_at):
        observed_at = timezone.make_aware(observed_at)
    if observed_at > timezone.now() + timedelta(seconds=300):
        raise ValidationError(
            {"observed_at": ["La date du contrôle ne peut pas être dans le futur."]}
        )

    has_context = context_vehicle is not None or context_driver is not None
    initial_analysis_status = (
        AuthorityReportAnalysisStatus.READY
        if fraud_run
        else AuthorityReportAnalysisStatus.PENDING
        if has_context
        else AuthorityReportAnalysisStatus.UNAVAILABLE
    )
    initial_severity = (
        fraud_run.request_data.get("severity", FraudSeverity.NONE)
        if fraud_run
        else FraudSeverity.NONE
    )
    initial_analysis = (
        {
            "run_id": str(fraud_run.pk),
            "answer": fraud_run.answer,
            "sources": fraud_run.sources,
            "limitations": fraud_run.limitations,
            "findings": fraud_run.request_data.get("findings", []),
        }
        if fraud_run
        else {}
    )
    payload_hash = _authority_report_payload_hash(
        client_id=client_id,
        target_type=target_type,
        target_id=target_id,
        reason_code=reason_code,
        description=description,
        location=location,
        inspection_id=inspection.pk if inspection else None,
        context_vehicle_id=context_vehicle.pk if context_vehicle else None,
        context_driver_id=context_driver.pk if context_driver else None,
        observed_at=(
            observed_at
            if observed_at_supplied
            else inspection.inspected_at if inspection is not None else None
        ),
        fraud_run_id=fraud_run.pk if fraud_run else None,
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
                context_vehicle=context_vehicle,
                context_driver=context_driver,
                observed_at=observed_at,
                fraud_analysis_status=initial_analysis_status,
                fraud_severity=initial_severity,
                fraud_analysis=initial_analysis,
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
        message=(
            f"Nouveau signalement : {report.get_target_type_display().lower()} · "
            f"{report.get_reason_code_display()}. Examen humain requis."
        ),
    )
    if not fraud_run and has_context:
        def enqueue_analysis():
            try:
                from apps.ai_agents.tasks import analyze_authority_report_fraud

                analyze_authority_report_fraud.delay(str(report.pk))
            except Exception:
                logger.exception(
                    "Could not enqueue MobiFraud analysis for authority report %s",
                    report.pk,
                )
                AuthorityReport.objects.filter(
                    pk=report.pk,
                    fraud_analysis_status=AuthorityReportAnalysisStatus.PENDING,
                ).update(
                    fraud_analysis_status=AuthorityReportAnalysisStatus.UNAVAILABLE,
                    fraud_analysis={
                        "answer": (
                            "L’analyse IA est indisponible. Le signalement est "
                            "conservé pour examen humain."
                        ),
                        "findings": [],
                        "limitations": ["Aucune décision automatique n’a été prise."],
                    },
                )

        transaction.on_commit(enqueue_analysis)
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
        serializer = AuthorityReportCreateSerializer(
            data=raw,
            context={"actor": actor},
        )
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
