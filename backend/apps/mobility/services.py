from datetime import datetime

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.models import UserRole
from apps.accounts.selectors import get_user_role
from apps.core.errors import Conflict
from apps.mobility.models import Shift, TrafficCount, TrafficLevel
from apps.registry.models import Assignment, Driver, Vehicle
from apps.registry.services import verify_assignment

SHIFT_WRITE_ROLES = (UserRole.DRIVER, UserRole.OWNER)
TRAFFIC_WRITE_ROLES = (UserRole.POLICE, UserRole.MUNICIPAL_AGENT)


def _require_role(actor, roles):
    if get_user_role(actor) not in roles:
        raise PermissionDenied()


def _can_manage_assignment(actor, assignment):
    role = get_user_role(actor)
    if role == UserRole.DRIVER:
        return assignment.driver.user_id == actor.pk
    if role == UserRole.OWNER:
        return assignment.vehicle.owner.user_id == actor.pk
    return False


def _get_assignment_for_actor(actor, assignment_id):
    assignment = (
        Assignment.objects.select_related(
            "vehicle__owner",
            "driver",
        )
        .filter(pk=assignment_id)
        .first()
    )
    if assignment is None:
        raise NotFound()
    if not _can_manage_assignment(actor, assignment):
        raise NotFound()
    return assignment


def _lock_assignment_scope(assignment):
    # These stable rows serialize overlapping starts even across different
    # assignments for the same driver or vehicle.
    Driver.objects.select_for_update().get(pk=assignment.driver_id)
    Vehicle.objects.select_for_update().get(pk=assignment.vehicle_id)


def _overlap_queryset(assignment, *, exclude_id=None):
    queryset = Shift.objects.filter(
        Q(assignment__driver_id=assignment.driver_id)
        | Q(assignment__vehicle_id=assignment.vehicle_id)
    )
    if exclude_id is not None:
        queryset = queryset.exclude(pk=exclude_id)
    return queryset


def _overlap_at_start(assignment, started_at):
    return _overlap_queryset(assignment).filter(
        started_at__lte=started_at,
    ).filter(Q(ended_at__isnull=True) | Q(ended_at__gt=started_at)).exists()


def _overlaps_interval(assignment, started_at, ended_at, *, exclude_id):
    return _overlap_queryset(assignment, exclude_id=exclude_id).filter(
        started_at__lt=ended_at,
    ).filter(Q(ended_at__isnull=True) | Q(ended_at__gt=started_at))


@transaction.atomic
def start_shift(*, actor, assignment_id, started_at):
    _require_role(actor, SHIFT_WRITE_ROLES)
    if not isinstance(started_at, datetime) or timezone.is_naive(started_at):
        raise ValidationError({"started_at": ["Une date avec fuseau horaire est requise."]})

    assignment = _get_assignment_for_actor(actor, assignment_id)
    _lock_assignment_scope(assignment)
    assignment = (
        Assignment.objects.select_for_update(of=("self",))
        .select_related("vehicle__owner", "driver")
        .get(pk=assignment.pk)
    )
    if not _can_manage_assignment(actor, assignment):
        raise NotFound()

    validation = verify_assignment(
        vehicle=assignment.vehicle,
        driver=assignment.driver,
        at=started_at,
    )
    if (
        not validation["is_valid"]
        or validation["assignment_id"] != str(assignment.pk)
    ):
        raise Conflict()

    return Shift.objects.create(
        assignment=assignment,
        created_by=actor,
        started_at=started_at,
        overlap_detected=_overlap_at_start(assignment, started_at),
    )


@transaction.atomic
def end_shift(*, actor, shift_id, ended_at):
    _require_role(actor, SHIFT_WRITE_ROLES)
    if not isinstance(ended_at, datetime) or timezone.is_naive(ended_at):
        raise ValidationError({"ended_at": ["Une date avec fuseau horaire est requise."]})

    initial = (
        Shift.objects.select_related(
            "assignment__vehicle__owner",
            "assignment__driver",
        )
        .filter(pk=shift_id)
        .first()
    )
    if initial is None:
        raise NotFound()
    if not _can_manage_assignment(actor, initial.assignment):
        raise NotFound()

    _lock_assignment_scope(initial.assignment)
    shift = (
        Shift.objects.select_related(
            "assignment__vehicle__owner",
            "assignment__driver",
        )
        .select_for_update(of=("self",))
        .filter(pk=shift_id)
        .first()
    )
    if shift is None:
        raise NotFound()
    if not _can_manage_assignment(actor, shift.assignment):
        raise NotFound()
    if shift.ended_at is not None:
        raise Conflict()
    if ended_at <= shift.started_at:
        raise ValidationError({"ended_at": ["La fin doit suivre le début."]})

    overlaps = _overlaps_interval(
        shift.assignment,
        shift.started_at,
        ended_at,
        exclude_id=shift.pk,
    )
    overlap_detected = shift.overlap_detected or overlaps.exists()
    if overlap_detected:
        overlaps.update(overlap_detected=True)

    shift.ended_at = ended_at
    shift.overlap_detected = overlap_detected
    shift.save(update_fields=["ended_at", "overlap_detected"])
    return shift


@transaction.atomic
def create_traffic_count(
    *,
    actor,
    started_at,
    location,
    duration_minutes=None,
    tuk_count=0,
    cyclo_count=0,
    zone="",
    traffic_level="",
    note="",
):
    _require_role(actor, TRAFFIC_WRITE_ROLES)
    if timezone.is_naive(started_at):
        raise ValidationError({"started_at": ["Une date avec fuseau horaire est requise."]})
    return TrafficCount.objects.create(
        agent=actor,
        started_at=started_at,
        duration_minutes=duration_minutes,
        tuk_count=tuk_count,
        cyclo_count=cyclo_count,
        traffic_level=traffic_level,
        note=note.strip(),
        zone=zone.strip().casefold(),
        location=location,
    )


def aggregate_traffic_counts(
    *,
    started_from=None,
    started_before=None,
    zone=None,
):
    """Aggregate legacy numeric counts only; qualitative observations are separate."""
    queryset = TrafficCount.objects.all()
    if started_from is not None:
        queryset = queryset.filter(started_at__gte=started_from)
    if started_before is not None:
        queryset = queryset.filter(started_at__lt=started_before)
    if zone is not None:
        queryset = queryset.filter(zone=zone.strip().casefold())
    numeric_counts = queryset.filter(traffic_level="").aggregate(
        count=Count("id"),
        duration_minutes=Coalesce(Sum("duration_minutes"), 0),
        tuk_count=Coalesce(Sum("tuk_count"), 0),
        cyclo_count=Coalesce(Sum("cyclo_count"), 0),
    )
    return numeric_counts


def aggregate_traffic_levels(*, started_from=None, started_before=None, zone=None):
    queryset = TrafficCount.objects.exclude(traffic_level="")
    if started_from is not None:
        queryset = queryset.filter(started_at__gte=started_from)
    if started_before is not None:
        queryset = queryset.filter(started_at__lt=started_before)
    if zone is not None:
        queryset = queryset.filter(zone=zone.strip().casefold())
    levels = {level: 0 for level, _label in TrafficLevel.choices}
    for row in queryset.values("traffic_level").annotate(total=Count("id")):
        levels[row["traffic_level"]] = row["total"]
    return {"count": queryset.count(), "traffic_levels": levels}
