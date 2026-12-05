from datetime import UTC, datetime
from uuid import uuid4

import pytest
from django.contrib.gis.geos import Point
from django.utils import timezone

from apps.control.models import Inspection
from apps.registry.models import Vehicle, VehicleType


@pytest.mark.django_db
def test_dashboard_trends_returns_monthly_series_for_municipal_users(
    client, municipal_user, owner, vehicle
):
    Vehicle.objects.filter(pk=vehicle.pk).update(
        created_at=timezone.make_aware(datetime(2026, 1, 10))
    )
    cyclo = Vehicle.objects.create(
        owner=owner,
        registration_number="TM-720-0002",
        type=VehicleType.CYCLO_POUSSE,
        status="ACTIVE",
        declared_zone="centre",
    )
    Vehicle.objects.filter(pk=cyclo.pk).update(
        created_at=timezone.make_aware(datetime(2026, 2, 5))
    )
    late_tuk = Vehicle.objects.create(
        owner=owner,
        registration_number="TM-720-0003",
        type=VehicleType.TUK_TUK,
        status="ACTIVE",
        declared_zone="centre",
    )
    Vehicle.objects.filter(pk=late_tuk.pk).update(
        created_at=datetime(2026, 2, 28, 22, tzinfo=UTC)
    )
    for month, result in ((2, "COMPLIANT"), (3, "NON_COMPLIANT")):
        Inspection.objects.create(
            client_id=uuid4(),
            vehicle=cyclo,
            driver=None,
            agent=municipal_user,
            inspected_at=(
                datetime(2026, 2, 28, 22, tzinfo=UTC)
                if month == 3
                else timezone.make_aware(datetime(2026, month, 5))
            ),
            location=Point(49.4, -18.15, srid=4326),
            result=result,
            reason_codes=[],
            payload_hash="a" * 64,
        )

    client.force_authenticate(municipal_user)

    response = client.get(
        "/api/v1/analytics/dashboard-trends/",
        {"from": "2026-01-15", "to": "2026-03-10"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "fleet": [
            {"month": "2026-01", "tuk_tuk": 1, "cyclo_pousse": 0},
            {"month": "2026-02", "tuk_tuk": 1, "cyclo_pousse": 1},
            {"month": "2026-03", "tuk_tuk": 2, "cyclo_pousse": 1},
        ],
        "inspections": [
            {"month": "2026-01", "compliant": 0, "non_compliant": 0, "unknown": 0},
            {"month": "2026-02", "compliant": 1, "non_compliant": 0, "unknown": 0},
            {"month": "2026-03", "compliant": 0, "non_compliant": 1, "unknown": 0},
        ],
    }


@pytest.mark.django_db
def test_dashboard_trends_rejects_reversed_period(client, municipal_user):
    client.force_authenticate(municipal_user)

    response = client.get(
        "/api/v1/analytics/dashboard-trends/",
        {"from": "2026-03-01", "to": "2026-02-01"},
    )

    assert response.status_code == 400
    assert "to" in response.json()["details"]
