from datetime import UTC, datetime, time, timedelta

from django.db.models import Q

from apps.control.selectors import inspections_for
from apps.mobility.selectors import traffic_counts_for_analytics
from apps.registry.models import Status
from apps.registry.selectors import drivers_for, vehicles_for


def period_bounds(from_date, to_date):
    start = datetime.combine(from_date, time.min, tzinfo=UTC)
    until = datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=UTC)
    return start, until


def active_vehicles_for(*, actor, from_date, to_date, zone=None):
    start, until = period_bounds(from_date, to_date)
    queryset = vehicles_for(actor).filter(
        status=Status.ACTIVE,
        created_at__gte=start,
        created_at__lt=until,
    )
    if zone is not None:
        queryset = queryset.filter(declared_zone__iexact=zone.strip())
    return queryset.order_by("id")


def inspections_in_period(*, actor, from_date, to_date, zone=None):
    start, until = period_bounds(from_date, to_date)
    queryset = inspections_for(actor).filter(
        inspected_at__gte=start,
        inspected_at__lt=until,
    )
    if zone is not None:
        normalized_zone = zone.strip()
        queryset = queryset.filter(
            Q(vehicle__declared_zone__iexact=normalized_zone)
            | Q(driver__assignments__vehicle__declared_zone__iexact=normalized_zone)
        ).distinct()
    return queryset.order_by("inspected_at", "id")


def inspection_frequency_rows(*, actor, from_date, to_date, zone=None):
    start, until = period_bounds(from_date, to_date)
    queryset = inspections_for(actor).filter(
        inspected_at__gte=start,
        inspected_at__lt=until,
    )
    if zone is not None:
        queryset = queryset.filter(vehicle__declared_zone__iexact=zone.strip())
    return queryset


def traffic_counts_in_period(*, from_date, to_date, zone=None):
    start, until = period_bounds(from_date, to_date)
    return traffic_counts_for_analytics(
        started_from=start,
        started_before=until,
        zone=zone,
    )


def active_vehicle_count(actor, zone=None):
    queryset = vehicles_for(actor).filter(status=Status.ACTIVE)
    if zone is not None:
        queryset = queryset.filter(declared_zone__iexact=zone.strip())
    return queryset.count()


def active_drivers_for(*, actor, from_date, to_date, zone=None):
    start, until = period_bounds(from_date, to_date)
    queryset = (
        drivers_for(actor)
        .prefetch_related("documents", "assignments__vehicle")
        .filter(
            status=Status.ACTIVE,
            created_at__gte=start,
            created_at__lt=until,
        )
    )
    if zone is not None:
        queryset = queryset.filter(
            assignments__vehicle__declared_zone__iexact=zone.strip()
        ).distinct()
    return queryset.order_by("id")
