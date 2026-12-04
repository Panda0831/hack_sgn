from datetime import UTC, datetime, time, timedelta

from apps.control.selectors import inspections_for
from apps.mobility.selectors import traffic_counts_for_analytics
from apps.registry.models import Status
from apps.registry.selectors import vehicles_for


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


def inspections_in_period(*, actor, from_date, to_date):
    start, until = period_bounds(from_date, to_date)
    return inspections_for(actor).filter(
        inspected_at__gte=start,
        inspected_at__lt=until,
    ).order_by("inspected_at", "id")


def traffic_counts_in_period(*, from_date, to_date, zone=None):
    start, until = period_bounds(from_date, to_date)
    return traffic_counts_for_analytics(
        started_from=start,
        started_before=until,
        zone=zone,
    )


def active_vehicle_count(actor):
    return vehicles_for(actor).filter(status=Status.ACTIVE).count()
