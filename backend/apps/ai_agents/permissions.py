from rest_framework.exceptions import MethodNotAllowed
from rest_framework.permissions import BasePermission

from apps.accounts.models import UserRole
from apps.accounts.selectors import get_user_role

AI_AGENT_ROLES = (
    UserRole.MUNICIPAL_AGENT,
    UserRole.DECISION_MAKER,
    UserRole.ADMIN,
)


class AIAgentPermission(BasePermission):
    def has_permission(self, request, view):
        role = get_user_role(request.user)
        if role is None:
            return False
        if request.method.lower() not in view.http_method_names:
            raise MethodNotAllowed(request.method)
        return role in getattr(view, "allowed_roles", AI_AGENT_ROLES)
