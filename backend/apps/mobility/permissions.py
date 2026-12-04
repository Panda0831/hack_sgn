from rest_framework.exceptions import MethodNotAllowed
from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.selectors import get_user_role


class MobilityPermission(BasePermission):
    """Enforce role-level access; selectors and services enforce object scope."""

    def has_permission(self, request, view):
        role = get_user_role(request.user)
        if role is None:
            return False
        if request.method.lower() not in view.http_method_names:
            raise MethodNotAllowed(request.method)
        roles = getattr(
            view,
            "read_roles" if request.method in SAFE_METHODS else "write_roles",
            None,
        )
        if roles is None:
            roles = getattr(view, "allowed_roles", ())
        return role in roles
