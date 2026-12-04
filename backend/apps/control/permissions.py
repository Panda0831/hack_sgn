from rest_framework.exceptions import MethodNotAllowed
from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.selectors import get_user_role


class ControlPermission(BasePermission):
    """Contrôle le rôle global ; le filtrage objet est fait par les selectors/services."""

    def has_permission(self, request, view):
        role = get_user_role(request.user)
        if role is None:
            return False
        if request.method.lower() not in view.http_method_names:
            raise MethodNotAllowed(request.method)
        if request.method in SAFE_METHODS:
            allowed = getattr(view, "read_roles", None)
        else:
            allowed = getattr(view, "write_roles", None)
        if allowed is None:
            allowed = getattr(view, "allowed_roles", ())
        return role in allowed
