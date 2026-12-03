import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User, UserRole
from apps.registry.models import (
    Owner,
    Status,
    Vehicle,
    VehicleType,
)


@pytest.fixture
def client():
    return APIClient()


def make_user(email, role):
    return User.objects.create_user(
        username=email.split("@")[0],
        email=email,
        password="Analytics-test 4821 secure!",
        role=role,
    )


@pytest.fixture
def municipal_user():
    return make_user("analytics-municipal@example.test", UserRole.MUNICIPAL_AGENT)


@pytest.fixture
def decision_user():
    return make_user("analytics-decision@example.test", UserRole.DECISION_MAKER)


@pytest.fixture
def admin_user():
    return make_user("analytics-admin@example.test", UserRole.ADMIN)


@pytest.fixture
def police_user():
    return make_user("analytics-police@example.test", UserRole.POLICE)


@pytest.fixture
def owner_user():
    return make_user("analytics-owner@example.test", UserRole.OWNER)


@pytest.fixture
def driver_user():
    return make_user("analytics-driver@example.test", UserRole.DRIVER)


@pytest.fixture
def owner(owner_user):
    return Owner.objects.create(user=owner_user, status=Status.ACTIVE)


@pytest.fixture
def other_owner():
    user = make_user("analytics-other-owner@example.test", UserRole.OWNER)
    return Owner.objects.create(user=user, status=Status.ACTIVE)


@pytest.fixture
def vehicle(owner):
    return Vehicle.objects.create(
        owner=owner,
        registration_number="TM-720-0001",
        type=VehicleType.TUK_TUK,
        status=Status.ACTIVE,
        declared_zone="centre",
    )


@pytest.fixture
def make_vehicle():
    def create(*, owner, suffix, status=Status.ACTIVE, zone="centre"):
        return Vehicle.objects.create(
            owner=owner,
            registration_number=f"TM-720-{suffix:04d}",
            type=VehicleType.TUK_TUK,
            status=status,
            declared_zone=zone,
        )

    return create
