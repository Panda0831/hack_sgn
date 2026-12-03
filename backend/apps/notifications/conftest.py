import itertools

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User, UserRole


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def make_user():
    sequence = itertools.count()

    def create(role=UserRole.OWNER):
        index = next(sequence)
        email = f"notifications-{index}@example.test"
        return User.objects.create_user(
            username=email.split("@")[0],
            email=email,
            password="Notifications-test 8215!",
            role=role,
        )

    return create
