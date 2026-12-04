from apps.accounts.models import UserRole
from apps.accounts.selectors import get_user_role
from apps.control.models import Inspection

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
