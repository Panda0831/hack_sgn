from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User, UserRole
from apps.registry.models import (
    Assignment,
    Document,
    DocumentType,
    Driver,
    Owner,
    Status,
    Vehicle,
    VehicleType,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def client():
    return APIClient()


def make_user(email, role):
    return User.objects.create_user(
        username=email.split("@")[0],
        email=email,
        password="Mobility-test 4821 secure!",
        role=role,
    )


@pytest.fixture
def owner_user():
    return make_user("mobility-owner@example.test", UserRole.OWNER)


@pytest.fixture
def other_owner_user():
    return make_user("mobility-other-owner@example.test", UserRole.OWNER)


@pytest.fixture
def driver_user():
    return make_user("mobility-driver@example.test", UserRole.DRIVER)


@pytest.fixture
def other_driver_user():
    return make_user("mobility-other-driver@example.test", UserRole.DRIVER)


@pytest.fixture
def police_user():
    return make_user("mobility-police@example.test", UserRole.POLICE)


@pytest.fixture
def municipal_agent_user():
    return make_user("mobility-agent@example.test", UserRole.MUNICIPAL_AGENT)


@pytest.fixture
def decision_maker_user():
    return make_user("mobility-decision@example.test", UserRole.DECISION_MAKER)


@pytest.fixture
def owner(owner_user):
    return Owner.objects.create(user=owner_user, status=Status.ACTIVE)


@pytest.fixture
def other_owner(other_owner_user):
    return Owner.objects.create(user=other_owner_user, status=Status.ACTIVE)


@pytest.fixture
def driver(driver_user):
    return Driver.objects.create(user=driver_user, status=Status.ACTIVE)


@pytest.fixture
def other_driver(other_driver_user):
    driver = Driver.objects.create(user=other_driver_user, status=Status.ACTIVE)
    expiry = timezone.localdate() + timedelta(days=30)
    for document_type in (DocumentType.IDENTITY_CARD, DocumentType.CAPACITY_CERTIFICATE):
        Document.objects.create(
            driver=driver,
            type=document_type,
            expires_on=expiry,
            file=f"registry/documents/other-driver-{document_type.lower()}.pdf",
            status=Status.ACTIVE,
            uploaded_by=other_driver_user,
        )
    return driver


@pytest.fixture
def vehicle(owner):
    return Vehicle.objects.create(
        owner=owner,
        registration_number="TM-710-0001",
        type=VehicleType.TUK_TUK,
        status=Status.ACTIVE,
    )


@pytest.fixture
def assignment(vehicle, driver, owner_user):
    expires_on = timezone.localdate() + timedelta(days=30)
    for document_type in (
        DocumentType.REGISTRATION_CARD,
        DocumentType.PATENTE,
        DocumentType.PURPLE_CARD,
        DocumentType.INSPECTION,
        DocumentType.CONFORMITY,
        DocumentType.INSURANCE,
        DocumentType.PROVISIONAL_LICENSE_1,
        DocumentType.PROVISIONAL_LICENSE_2,
        DocumentType.OPERATING_AUTHORIZATION,
    ):
        Document.objects.create(
            vehicle=vehicle,
            type=document_type,
            expires_on=expires_on,
            file=f"registry/documents/{document_type.lower()}.pdf",
            status=Status.ACTIVE,
            uploaded_by=owner_user,
        )
    for document_type in (DocumentType.IDENTITY_CARD, DocumentType.CAPACITY_CERTIFICATE):
        Document.objects.create(
            driver=driver,
            type=document_type,
            expires_on=expires_on,
            file=f"registry/documents/driver-{document_type.lower()}.pdf",
            status=Status.ACTIVE,
            uploaded_by=driver.user,
        )
    return Assignment.objects.create(
        vehicle=vehicle,
        driver=driver,
        starts_at=timezone.now() - timedelta(hours=2),
        created_by=owner_user,
    )


@pytest.fixture
def compliant_other_driver(other_driver, other_driver_user):
    expires_on = timezone.localdate() + timedelta(days=30)
    for document_type in (DocumentType.IDENTITY_CARD, DocumentType.CAPACITY_CERTIFICATE):
        Document.objects.create(
            driver=other_driver,
            type=document_type,
            expires_on=expires_on,
            file=f"registry/documents/other-driver-{document_type.lower()}.pdf",
            status=Status.ACTIVE,
            uploaded_by=other_driver_user,
        )
    return other_driver
