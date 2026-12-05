from datetime import datetime, time, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from django.contrib.gis.geos import Point
from django.utils import timezone

from apps.control.models import Inspection, InspectionResult
from apps.registry.models import Status, Vehicle, VehicleType

pytestmark = pytest.mark.django_db

LOCAL_ZONE = ZoneInfo("Indian/Antananarivo")


def _inspection(agent, *, at, vehicle=None, result=InspectionResult.UNKNOWN, reasons=None):
    return Inspection.objects.create(
        client_id=uuid4(),
        vehicle=vehicle,
        agent=agent,
        inspected_at=at,
        location=Point(49.4, -18.15, srid=4326),
        result=result,
        reason_codes=reasons or [],
        payload_hash="a" * 64,
    )


def test_mobility_pulse_aggregates_inspections_and_distinct_vehicles(
    client, municipal_user, police_user, owner
):
    today = timezone.localdate()
    observed_at = datetime.combine(today, time(10, 0), tzinfo=LOCAL_ZONE)
    tuk_tuk = Vehicle.objects.create(
        owner=owner,
        registration_number="MP-001",
        type=VehicleType.TUK_TUK,
        declared_zone="Centre",
        status=Status.ACTIVE,
    )
    cyclo = Vehicle.objects.create(
        owner=owner,
        registration_number="MP-002",
        type=VehicleType.CYCLO_POUSSE,
        declared_zone="Centre",
        status=Status.ACTIVE,
    )
    _inspection(
        police_user,
        at=observed_at,
        vehicle=tuk_tuk,
        result=InspectionResult.COMPLIANT,
    )
    _inspection(
        police_user,
        at=observed_at,
        vehicle=tuk_tuk,
        result=InspectionResult.NON_COMPLIANT,
        reasons=["DOCUMENT_EXPIRED"],
    )
    _inspection(
        police_user,
        at=observed_at,
        vehicle=cyclo,
        result=InspectionResult.COMPLIANT,
    )
    _inspection(police_user, at=observed_at)

    client.force_authenticate(municipal_user)
    response = client.get(
        "/api/v1/analytics/mobility-pulse/",
        {"from": today.isoformat(), "to": today.isoformat()},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["summary"]["total_controls"] == 4
    assert data["summary"]["tuk_tuk_controls"] == 2
    assert data["summary"]["cyclo_pousse_controls"] == 1
    assert data["summary"]["unknown_category_controls"] == 1
    assert data["summary"]["unique_vehicles"] == 2
    tuk_summary = next(
        item for item in data["compliance_by_category"] if item["category"] == "TUK_TUK"
    )
    assert tuk_summary["compliant"] == 1
    assert tuk_summary["non_compliant"] == 1
    assert tuk_summary["compliance_rate"] == 50
    assert data["non_compliance_reasons"] == [
        {"code": "DOCUMENT_EXPIRED", "count": 1}
    ]
    assert data["weekday_hour_heatmap"]["observed_days"] == 1
    assert len(data["weekday_hour_heatmap"]["cells"]) == 7 * 24
    assert data["road_axes"] == []
    assert data["summary"]["top_road_axis"] is None
    assert any("axe routier" in item.lower() for item in data["limitations"])


def test_mobility_pulse_filters_by_category_and_declared_zone(
    client, municipal_user, police_user, owner
):
    today = timezone.localdate()
    observed_at = datetime.combine(today, time(14, 0), tzinfo=LOCAL_ZONE)
    tuk_tuk = Vehicle.objects.create(
        owner=owner,
        registration_number="MP-003",
        type=VehicleType.TUK_TUK,
        declared_zone="Nord",
        status=Status.ACTIVE,
    )
    other_zone = Vehicle.objects.create(
        owner=owner,
        registration_number="MP-004",
        type=VehicleType.CYCLO_POUSSE,
        declared_zone="Sud",
        status=Status.ACTIVE,
    )
    _inspection(police_user, at=observed_at, vehicle=tuk_tuk)
    _inspection(police_user, at=observed_at, vehicle=other_zone)

    client.force_authenticate(municipal_user)
    response = client.get(
        "/api/v1/analytics/mobility-pulse/",
        {
            "from": today.isoformat(),
            "to": today.isoformat(),
            "category": VehicleType.TUK_TUK,
            "zone": "Nord",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["summary"]["total_controls"] == 1
    assert data["summary"]["tuk_tuk_controls"] == 1
    assert data["zone_concentration"] == [
        {"zone": "Nord", "total": 1, "tuk_tuk": 1, "cyclo_pousse": 0}
    ]


def test_mobility_pulse_rejects_invalid_period_and_unknown_filter(
    client, municipal_user
):
    today = timezone.localdate()
    client.force_authenticate(municipal_user)

    reversed_period = client.get(
        "/api/v1/analytics/mobility-pulse/",
        {"from": today.isoformat(), "to": (today - timedelta(days=1)).isoformat()},
    )
    unknown_filter = client.get(
        "/api/v1/analytics/mobility-pulse/",
        {"from": today.isoformat(), "to": today.isoformat(), "roads": "main"},
    )

    assert reversed_period.status_code == 400
    assert unknown_filter.status_code == 400
