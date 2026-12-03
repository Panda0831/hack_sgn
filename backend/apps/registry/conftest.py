
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.accounts.models import User, UserRole
from apps.registry.models import (
    Driver,
    Owner,
    Status,
    Vehicle,
    VehicleType,
)

PASSWORD = "Registry-case 5813 violet!"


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


