import itertools

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User, UserRole
from apps.registry.models import (
    Document,
    DocumentType,
    Owner,
    Status,
    Vehicle,
    VehicleType,
)


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def make_user():
    sequence = itertools.count()

    def create(role=UserRole.ADMIN):
        index = next(sequence)
        email = f"ai-agents-{index}@example.test"
        return User.objects.create_user(
            username=email.split("@")[0],
            email=email,
            password="AI-agents-test 5183!",
            role=role,
        )

    return create


@pytest.fixture
def municipal_user(make_user):
    return make_user(UserRole.MUNICIPAL_AGENT)


@pytest.fixture
def admin_user(make_user):
    return make_user(UserRole.ADMIN)


@pytest.fixture
def owner_user(make_user):
    return make_user(UserRole.OWNER)


@pytest.fixture
def owner(owner_user):
    return Owner.objects.create(user=owner_user, status=Status.ACTIVE)


@pytest.fixture
def vehicle(owner):
    return Vehicle.objects.create(
        owner=owner,
        registration_number="AI-501-0001",
        type=VehicleType.TUK_TUK,
        status=Status.ACTIVE,
        declared_zone="centre",
    )


@pytest.fixture
def document(vehicle, owner_user):
    from datetime import timedelta

    from django.utils import timezone

    return Document.objects.create(
        vehicle=vehicle,
        type=DocumentType.INSURANCE,
        expires_on=timezone.localdate() + timedelta(days=30),
        file="ai_agents/insurance.pdf",
        status=Status.ACTIVE,
        uploaded_by=owner_user,
    )
