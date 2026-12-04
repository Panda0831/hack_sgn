
import base64
import json
from datetime import timedelta

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User, UserRole
from apps.registry.models import (
    Document,
    DocumentType,
    Driver,
    Owner,
    Status,
    Vehicle,
    VehicleType,
)

PASSWORD = "Registry-case 5813 violet!"


@pytest.fixture(autouse=True)
def registry_qr_keys(settings):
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


@pytest.fixture(autouse=True)
def private_media(tmp_path, monkeypatch):
    from apps.registry import storage

    monkeypatch.setattr(storage.private_storage, "_location", str(tmp_path))
    for attribute in ("location", "base_location", "base_url"):
        storage.private_storage.__dict__.pop(attribute, None)
    yield tmp_path
    for attribute in ("location", "base_location", "base_url"):
        storage.private_storage.__dict__.pop(attribute, None)


@pytest.fixture
def client():
    return APIClient()


def make_user(email, role):
    return User.objects.create_user(
        username=email.split("@")[0], email=email, password=PASSWORD, role=role
    )


@pytest.fixture
def owner_user():
    return make_user("owner@example.test", UserRole.OWNER)


@pytest.fixture
def other_owner_user():
    return make_user("other-owner@example.test", UserRole.OWNER)


@pytest.fixture
def driver_user():
    return make_user("driver@example.test", UserRole.DRIVER)


@pytest.fixture
def second_driver_user():
    return make_user("driver2@example.test", UserRole.DRIVER)


@pytest.fixture
def agent_user():
    return make_user("agent@example.test", UserRole.MUNICIPAL_AGENT)


@pytest.fixture
def admin_user():
    return make_user("admin@example.test", UserRole.ADMIN)


@pytest.fixture
def police_user():
    return make_user("police@example.test", UserRole.POLICE)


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
def second_driver(second_driver_user):
    return Driver.objects.create(user=second_driver_user, status=Status.ACTIVE)


@pytest.fixture
def vehicle(owner):
    return Vehicle.objects.create(
        owner=owner,
        registration_number="TM-501-0001",
        type=VehicleType.TUK_TUK,
        status=Status.ACTIVE,
    )


@pytest.fixture
def compliant_vehicle(vehicle, owner_user):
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
            file=f"registry/documents/compliant-{document_type.lower()}.pdf",
            status=Status.ACTIVE,
            uploaded_by=owner_user,
        )
    return vehicle


@pytest.fixture
def compliant_driver(driver, driver_user):
    expires_on = timezone.localdate() + timedelta(days=30)
    for document_type in (DocumentType.IDENTITY_CARD, DocumentType.CAPACITY_CERTIFICATE):
        Document.objects.create(
            driver=driver,
            type=document_type,
            expires_on=expires_on,
            file=f"registry/documents/compliant-driver-{document_type.lower()}.pdf",
            status=Status.ACTIVE,
            uploaded_by=driver_user,
        )
    return driver


@pytest.fixture
def authenticated(client):
    def authenticate(user):
        client.force_authenticate(user)
        return client

    return authenticate


def pdf_upload(name="permit.pdf", content=None):
    return SimpleUploadedFile(
        name,
        content if content is not None else b"%PDF-1.4\n% demo\n",
        content_type="application/pdf",
    )


