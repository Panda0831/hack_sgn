from django.db.models import Prefetch, Q

from apps.accounts.models import UserRole
from apps.accounts.selectors import get_user_role
from apps.registry.models import (
    Assignment,
    Document,
    Driver,
    IssuedDocument,
    Owner,
    Vehicle,
)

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
    queryset = Vehicle.objects.select_related("owner").prefetch_related(
        "documents",
        Prefetch(
            "issued_documents",
            queryset=IssuedDocument.objects.only(
                "id",
                "vehicle_id",
                "document_type",
                "status",
                "is_demo",
                "expires_at",
                "revoked_at",
            ),
        ),
    )
    if role == UserRole.OWNER:
        return queryset.filter(owner__user=user)
    if role == UserRole.DRIVER:
        return queryset.filter(assignments__driver__user=user).distinct()
    if role in MUNICIPAL_ROLES:
        return queryset
    return queryset.none()


def documents_for(user):
    role = get_user_role(user)
    queryset = Document.objects.select_related("owner", "vehicle", "driver")
    if role == UserRole.OWNER:
        return queryset.filter(Q(vehicle__owner__user=user) | Q(owner__user=user))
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
    if role in (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN):
        return Owner.objects.all()
    return Owner.objects.none()


def writable_drivers_for(user):
    role = get_user_role(user)
    if role == UserRole.DRIVER:
        return Driver.objects.filter(user=user)
    if role in (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN):
        return Driver.objects.all()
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
    queryset = Document.objects.select_related("owner", "vehicle", "driver")
    if role == UserRole.OWNER:
        return queryset.filter(Q(vehicle__owner__user=user) | Q(owner__user=user))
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


def issued_documents_for(user):
    role = get_user_role(user)
    queryset = IssuedDocument.objects.select_related(
        "driver",
        "vehicle",
        "beneficiary",
        "approved_by",
        "revoked_by",
    )
    if role in (UserRole.OWNER, UserRole.DRIVER):
        return queryset.filter(beneficiary=user)
    if role in (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN):
        return queryset
    return queryset.none()


def issued_document_for(*, user, document_id):
    return issued_documents_for(user).filter(pk=document_id).first()
