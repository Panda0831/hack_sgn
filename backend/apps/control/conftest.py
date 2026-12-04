import base64
import json
from datetime import timedelta

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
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

PASSWORD = "Control-case 5813 violet!"


@pytest.fixture(autouse=True)
def control_keys(settings):
    private_key = Ed25519PrivateKey.generate()
    seed = private_key.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    settings.CONTROL_QR_KEYS = json.dumps(
        {"test": base64.urlsafe_b64encode(seed).decode().rstrip("=")}
    )
    settings.CONTROL_QR_ACTIVE_KID = "test"
    settings.CONTROL_SYNC_MAX_AGE_SECONDS = 86400
    settings.CONTROL_SYNC_MAX_ITEMS = 100
    settings.CONTROL_INSPECTION_FUTURE_SKEW_SECONDS = 300


@pytest.fixture
def client():
    return APIClient()


def make_user(email, role):
    return User.objects.create_user(
        username=email.split("@")[0], email=email, password=PASSWORD, role=role
    )


@pytest.fixture
def owner_user():
    return make_user("control-owner@example.test", UserRole.OWNER)


@pytest.fixture
def other_owner_user():
    return make_user("control-other-owner@example.test", UserRole.OWNER)


@pytest.fixture
def driver_user():
    return make_user("control-driver@example.test", UserRole.DRIVER)


@pytest.fixture
def other_driver_user():
    return make_user("control-other-driver@example.test", UserRole.DRIVER)


@pytest.fixture
def agent_user():
    return make_user("control-agent@example.test", UserRole.MUNICIPAL_AGENT)


@pytest.fixture
def decision_user():
    return make_user("control-decision@example.test", UserRole.DECISION_MAKER)


@pytest.fixture
def admin_user():
    return make_user("control-admin@example.test", UserRole.ADMIN)


@pytest.fixture
def police_user():
    return make_user("control-police@example.test", UserRole.POLICE)


@pytest.fixture
def other_police_user():
    return make_user("control-other-police@example.test", UserRole.POLICE)


@pytest.fixture
def owner(owner_user):
    return Owner.objects.create(user=owner_user, status=Status.ACTIVE)


@pytest.fixture
def driver(driver_user):
    return Driver.objects.create(user=driver_user, status=Status.ACTIVE)


@pytest.fixture
def vehicle(owner):
    return Vehicle.objects.create(
        owner=owner,
        registration_number="TM-700-0001",
        type=VehicleType.TUK_TUK,
        status=Status.ACTIVE,
    )


@pytest.fixture
def pending_vehicle(owner):
    return Vehicle.objects.create(
        owner=owner,
        registration_number="TM-700-0002",
        type=VehicleType.CYCLO_POUSSE,
        status=Status.PENDING,
    )


@pytest.fixture
def pending_driver(driver_user):
    return Driver.objects.create(user=driver_user, status=Status.PENDING)


@pytest.fixture
def operating_permit(vehicle, owner_user, driver):
    permit = Document.objects.create(
        vehicle=vehicle,
        type=DocumentType.OPERATING_PERMIT,
        expires_on=timezone.localdate() + timedelta(days=30),
        file="registry/documents/control-permit.pdf",
        status=Status.ACTIVE,
        uploaded_by=owner_user,
    )
    required_vehicle_documents = (
        DocumentType.REGISTRATION_CARD,
        DocumentType.PATENTE,
        DocumentType.PURPLE_CARD,
        DocumentType.INSPECTION,
        DocumentType.CONFORMITY,
        DocumentType.INSURANCE,
        DocumentType.PROVISIONAL_LICENSE_1,
        DocumentType.PROVISIONAL_LICENSE_2,
        DocumentType.OPERATING_AUTHORIZATION,
    )
    for document_type in required_vehicle_documents:
        Document.objects.create(
            vehicle=vehicle,
            type=document_type,
            expires_on=timezone.localdate() + timedelta(days=30),
            file=f"registry/documents/control-{document_type.lower()}.pdf",
            status=Status.ACTIVE,
            uploaded_by=owner_user,
        )
    for document_type in (DocumentType.IDENTITY_CARD, DocumentType.CAPACITY_CERTIFICATE):
        Document.objects.create(
            driver=driver,
            type=document_type,
            expires_on=timezone.localdate() + timedelta(days=30),
            file=f"registry/documents/control-driver-{document_type.lower()}.pdf",
            status=Status.ACTIVE,
            uploaded_by=owner_user,
        )
    return permit
@pytest.fixture
def driver_identity(driver, driver_user):
    return Document.objects.create(
        driver=driver,
        type=DocumentType.IDENTITY_CARD,
        expires_on=timezone.localdate() + timedelta(days=30),
        file="registry/documents/control-driver-identity.pdf",
        status=Status.ACTIVE,
        uploaded_by=driver_user,
    )


@pytest.fixture
def driver_capacity(driver, driver_user):
    return Document.objects.create(
        driver=driver,
        type=DocumentType.CAPACITY_CERTIFICATE,
        expires_on=timezone.localdate() + timedelta(days=30),
        file="registry/documents/control-driver-capacity.pdf",
        status=Status.ACTIVE,
        uploaded_by=driver_user,
    )


@pytest.fixture
def assignment(vehicle, driver, owner_user):
    return Assignment.objects.create(
        vehicle=vehicle,
        driver=driver,
        starts_at=timezone.now() - timedelta(hours=1),
        ends_at=None,
        created_by=owner_user,
    )


def issue_vehicle_qr(client, actor, vehicle):
    client.force_authenticate(actor)
    response = client.post(f"/api/v1/vehicles/{vehicle.pk}/qr/")
    assert response.status_code == 201, response.data
    return response.json()


def issue_driver_qr(client, actor, driver):
    client.force_authenticate(actor)
    response = client.post(f"/api/v1/drivers/{driver.pk}/qr/")
    assert response.status_code == 201, response.data
    return response.json()
