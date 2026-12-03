from rest_framework.exceptions import MethodNotAllowed
from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.selectors import get_user_role


class RegistryPermission(BasePermission):
    """Contrôle le rôle global ; le filtrage objet est fait par les querysets."""

    def has_permission(self, request, view):
        role = get_user_role(request.user)
        if role is None:
            return False
        if request.method.lower() not in view.http_method_names:
            raise MethodNotAllowed(request.method)
        allowed = (
            getattr(view, "read_roles", ())
            if request.method in SAFE_METHODS
            else getattr(view, "write_roles", ())
        )
        return role in allowed
