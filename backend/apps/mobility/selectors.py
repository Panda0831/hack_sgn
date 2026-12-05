from apps.accounts.models import UserRole
from apps.accounts.selectors import get_user_role
from apps.mobility.models import Shift, TrafficCount

MUNICIPAL_ROLES = (
    UserRole.MUNICIPAL_AGENT,
    UserRole.DECISION_MAKER,
    UserRole.ADMIN,
)
SHIFT_READ_ROLES = (UserRole.OWNER, UserRole.DRIVER, *MUNICIPAL_ROLES)
TRAFFIC_READ_ROLES = (UserRole.POLICE, *MUNICIPAL_ROLES)


def shifts_for(user):
    role = get_user_role(user)
    queryset = Shift.objects.select_related(
        "assignment__vehicle",
        "assignment__vehicle__owner",
        "assignment__driver",
        "created_by",
    )
    if role == UserRole.DRIVER:
        return queryset.filter(assignment__driver__user=user)
    if role == UserRole.OWNER:
        return queryset.filter(assignment__vehicle__owner__user=user)
    if role in MUNICIPAL_ROLES:
        return queryset
    return queryset.none()


def traffic_counts_for():
    return TrafficCount.objects.select_related("agent")


def traffic_counts_for_analytics(
    *,
    started_from=None,
    started_before=None,
    zone=None,
):
    queryset = TrafficCount.objects.only(
        "id",
        "started_at",
        "tuk_count",
        "cyclo_count",
        "traffic_level",
        "zone",
        "location",
    )
    if started_from is not None:
        queryset = queryset.filter(started_at__gte=started_from)
    if started_before is not None:
        queryset = queryset.filter(started_at__lt=started_before)
    if zone is not None:
        queryset = queryset.filter(zone=zone.strip().casefold())
    return queryset.order_by("started_at", "id")
