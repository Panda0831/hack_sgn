from rest_framework.permissions import BasePermission

from apps.accounts.models import UserRole
from apps.accounts.selectors import get_user_role


class HasRole(BasePermission):
    """Set allowed_roles on the view. An empty policy denies access."""

    def has_permission(self, request, view):
        role = get_user_role(request.user)
        return role is not None and role in getattr(view, "allowed_roles", ())


class IsAdminAccount(BasePermission):
    def has_permission(self, request, view):
        return get_user_role(request.user) == UserRole.ADMIN


class IsCurrentUser(BasePermission):
    """Object permission for views returning an accounts.User instance."""

    def has_permission(self, request, view):
        return get_user_role(request.user) is not None

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view) and obj == request.user
