from apps.accounts.models import UserRole
from apps.accounts.selectors import get_user_role
from apps.control.models import AuthorityReport, Inspection

MUNICIPAL_ROLES = (
    UserRole.MUNICIPAL_AGENT,
    UserRole.DECISION_MAKER,
    UserRole.ADMIN,
)


def inspections_for(user):
    role = get_user_role(user)
    queryset = Inspection.objects.select_related("vehicle", "driver", "agent")
    if role == UserRole.POLICE:
        return queryset.filter(agent=user)
    if role in MUNICIPAL_ROLES:
        return queryset
    return queryset.none()


def authority_reports_for(user):
    role = get_user_role(user)
    queryset = AuthorityReport.objects.select_related(
        "reporter",
        "assigned_to",
        "decided_by",
        "vehicle",
        "driver",
        "owner",
        "document",
        "assignment",
        "inspection",
        "context_vehicle__owner",
        "context_driver",
        "inspection__vehicle__owner",
        "inspection__driver",
        "assignment__vehicle__owner",
        "assignment__driver",
        "document__vehicle__owner",
        "document__driver",
    ).prefetch_related("evidence")
    if role == UserRole.POLICE:
        return queryset.filter(reporter=user)
    if role in MUNICIPAL_ROLES:
        return queryset
    return queryset.none()
