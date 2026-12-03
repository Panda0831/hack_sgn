from django.db.models import Q

from apps.accounts.models import UserRole
from apps.accounts.selectors import get_user_role
from apps.registry.models import Assignment, Document, Driver, Owner, Vehicle

MUNICIPAL_ROLES = (UserRole.MUNICIPAL_AGENT, UserRole.DECISION_MAKER, UserRole.ADMIN)


def owners_for(user):
    role = get_user_role(user)
    queryset = Owner.objects.select_related("user")
    if role == UserRole.OWNER:
        return queryset.filter(user=user)
    if role == UserRole.DRIVER:
        return queryset.filter(vehicles__assignments__driver__user=user).distinct()
    if role in MUNICIPAL_ROLES:
        return queryset
    return queryset.none()


def drivers_for(user):
    role = get_user_role(user)
    queryset = Driver.objects.select_related("user")
    if role == UserRole.DRIVER:
        return queryset.filter(user=user)
    if role == UserRole.OWNER:
        return queryset.filter(assignments__vehicle__owner__user=user).distinct()
    if role in MUNICIPAL_ROLES:
        return queryset
    return queryset.none()


def vehicles_for(user):
    role = get_user_role(user)
    queryset = Vehicle.objects.select_related("owner").prefetch_related("documents")
    if role == UserRole.OWNER:
        return queryset.filter(owner__user=user)
    if role == UserRole.DRIVER:
        return queryset.filter(assignments__driver__user=user).distinct()
    if role in MUNICIPAL_ROLES:
        return queryset
    return queryset.none()


def documents_for(user):
    role = get_user_role(user)
    queryset = Document.objects.select_related("vehicle", "driver")
    if role == UserRole.OWNER:
        return queryset.filter(vehicle__owner__user=user)
    if role == UserRole.DRIVER:
        return queryset.filter(
            Q(driver__user=user) | Q(vehicle__assignments__driver__user=user)
        ).distinct()
    if role in MUNICIPAL_ROLES:
        return queryset
    return queryset.none()


def assignments_for(user):
    role = get_user_role(user)
    queryset = Assignment.objects.select_related("vehicle", "driver")
    if role == UserRole.OWNER:
        return queryset.filter(vehicle__owner__user=user)
    if role == UserRole.DRIVER:
        return queryset.filter(driver__user=user)
    if role in MUNICIPAL_ROLES:
        return queryset
    return queryset.none()


def writable_owners_for(user):
    role = get_user_role(user)
    if role == UserRole.OWNER:
        return Owner.objects.filter(user=user)
    return Owner.objects.none()


def writable_drivers_for(user):
    role = get_user_role(user)
    if role == UserRole.DRIVER:
        return Driver.objects.filter(user=user)
    return Driver.objects.none()


def writable_vehicles_for(user):
    role = get_user_role(user)
    queryset = Vehicle.objects.select_related("owner")
    if role == UserRole.OWNER:
        return queryset.filter(owner__user=user)
    if role in (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN):
        return queryset
    return queryset.none()


def writable_documents_for(user):
    role = get_user_role(user)
    queryset = Document.objects.select_related("vehicle", "driver")
    if role == UserRole.OWNER:
        return queryset.filter(vehicle__owner__user=user)
    if role == UserRole.DRIVER:
        return queryset.filter(driver__user=user)
    if role in (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN):
        return queryset
    return queryset.none()


def writable_assignments_for(user):
    role = get_user_role(user)
    queryset = Assignment.objects.select_related("vehicle", "driver")
    if role == UserRole.OWNER:
        return queryset.filter(vehicle__owner__user=user)
    if role == UserRole.DRIVER:
        return queryset.filter(driver__user=user)
    if role in (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN):
        return queryset
    return queryset.none()
