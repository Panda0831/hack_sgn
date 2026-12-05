from datetime import UTC, datetime, time, timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.contrib.gis.geos import Point
from django.utils import timezone

from apps.control.models import Inspection, InspectionResult
from apps.mobility.models import Shift, TrafficCount
from apps.registry.models import (
    Assignment,
    Document,
    DocumentType,
    Driver,
    Status,
    Vehicle,
    VehicleType,
)

pytestmark = pytest.mark.django_db


def _period(from_date=None, to_date=None, **extra):
    today = timezone.localdate()
    return {
        "from": (from_date or today - timedelta(days=1)).isoformat(),
        "to": (to_date or today).isoformat(),
        **extra,
    }


def _date_start(value):
    return datetime.combine(value, time.min, tzinfo=UTC)


def _create_document(vehicle, uploaded_by, document_type):
    document = Document.objects.create(
        vehicle=vehicle,
        type=document_type,
        expires_on=timezone.localdate() + timedelta(days=30),
        file=f"registry/analytics-{uuid4()}.pdf",
        status=Status.ACTIVE,
        uploaded_by=uploaded_by,
    )
    if document_type == DocumentType.OPERATING_PERMIT:
        for required_type in (
            DocumentType.REGISTRATION_CARD,
            DocumentType.PATENTE,
            DocumentType.PURPLE_CARD,
            DocumentType.INSPECTION,
            DocumentType.CONFORMITY,
            DocumentType.INSURANCE,
            DocumentType.PROVISIONAL_LICENSE_1,
            DocumentType.PROVISIONAL_LICENSE_2,
        ):
            Document.objects.create(
                vehicle=vehicle,
                type=required_type,
                expires_on=timezone.localdate() + timedelta(days=30),
                file=f"registry/analytics-{uuid4()}.pdf",
                status=Status.ACTIVE,
                uploaded_by=uploaded_by,
            )
    return document


def _create_traffic_count(
    agent,
    *,
    started_at,
    location=(49.4, -18.15),
    tuk_count=12,
    cyclo_count=8,
    duration_minutes=5,
    zone="centre",
):
    return TrafficCount.objects.create(
        agent=agent,
        started_at=started_at,
        location=Point(*location, srid=4326),
        tuk_count=tuk_count,
        cyclo_count=cyclo_count,
        duration_minutes=duration_minutes,
        zone=zone,
    )


def _create_inspection(
    agent,
    *,
    inspected_at,
    location=(49.4, -18.15),
    vehicle=None,
):
    return Inspection.objects.create(
        client_id=uuid4(),
        vehicle=vehicle,
        agent=agent,
        inspected_at=inspected_at,
        location=Point(*location, srid=4326),
        result=InspectionResult.UNKNOWN,
        reason_codes=[],
        payload_hash="a" * 64,
    )


def test_inspection_frequency_groups_registered_zones_and_vehicle_types(
    client,
    municipal_user,
    police_user,
    vehicle,
    owner,
):
    today = timezone.localdate()
    moment = _date_start(today) + timedelta(hours=12)
    cyclo = Vehicle.objects.create(
        owner=owner,
        registration_number="TM-720-CY01",
        type=VehicleType.CYCLO_POUSSE,
        status=Status.ACTIVE,
        declared_zone="centre",
    )
    unknown_zone = Vehicle.objects.create(
        owner=owner,
        registration_number="TM-720-CY02",
        type=VehicleType.CYCLO_POUSSE,
        status=Status.ACTIVE,
        declared_zone="",
    )
    _create_inspection(police_user, inspected_at=moment, vehicle=vehicle)
    _create_inspection(
        police_user,
        inspected_at=moment + timedelta(minutes=1),
        vehicle=cyclo,
    )
    _create_inspection(
        police_user,
        inspected_at=moment + timedelta(minutes=2),
        vehicle=unknown_zone,
    )
    _create_inspection(
        police_user,
        inspected_at=moment + timedelta(minutes=3),
    )
    assert not Assignment.objects.exists()

    client.force_authenticate(municipal_user)
    response = client.get(
        "/api/v1/analytics/inspection-frequency/",
        _period(today, today),
    )

    assert response.status_code == 200
    data = response.json()
    assert data["zones"] == [
        {
            "zone": "centre",
            "tuk_tuk_count": 1,
            "cyclo_count": 1,
            "unidentified_count": 0,
            "total": 2,
        },
        {
            "zone": "Zone non renseignée",
            "tuk_tuk_count": 0,
            "cyclo_count": 1,
            "unidentified_count": 1,
            "total": 2,
        },
    ]
    assert any("association" in item.lower() for item in data["limitations"])


def test_overview_counts_active_compliance_states_and_zone(
    client,
    municipal_user,
    owner,
    other_owner,
    owner_user,
    make_vehicle,
    vehicle,
):
    _create_document(vehicle, owner_user, DocumentType.OPERATING_PERMIT)
    non_compliant = make_vehicle(owner=other_owner, suffix=2)
    _create_document(non_compliant, owner_user, DocumentType.INSURANCE)
    make_vehicle(owner=other_owner, suffix=3, zone="centre")
    make_vehicle(owner=owner, suffix=4, status=Status.SUSPENDED)

    client.force_authenticate(municipal_user)
    response = client.get(
        "/api/v1/analytics/overview/",
        _period(zone="CENTRE"),
    )

    assert response.status_code == 200
    data = response.json()
    assert data["active_vehicles"] == 3
    assert data["compliant"] == 1
    assert data["non_compliant"] == 1
    assert data["unknown"] == 1
    assert data["period"]["from"] == _period()["from"]

    filtered = client.get(
        "/api/v1/analytics/overview/",
        _period(zone="centre"),
    )
    assert filtered.json()["active_vehicles"] == 3


def test_overview_zero_records_and_invalid_period(client, admin_user):
    client.force_authenticate(admin_user)
    response = client.get(
        "/api/v1/analytics/overview/",
        _period(
            from_date=timezone.localdate() - timedelta(days=60),
            to_date=timezone.localdate() - timedelta(days=30),
        ),
    )
    assert response.status_code == 200
    assert response.json()["active_vehicles"] == 0
    assert response.json()["compliant"] == 0
    assert response.json()["non_compliant"] == 0
    assert response.json()["unknown"] == 0

    response = client.get(
        "/api/v1/analytics/overview/",
        _period(
            from_date=timezone.localdate(),
            to_date=timezone.localdate() - timedelta(days=1),
        ),
    )
    assert response.status_code == 400


def test_heatmap_keeps_inspections_and_counts_separate(
    client, municipal_user, police_user, owner, vehicle
):
    today = timezone.localdate()
    moment = _date_start(today) + timedelta(hours=12)
    _create_traffic_count(
        police_user,
        started_at=moment,
        tuk_count=12,
        cyclo_count=8,
    )
    _create_traffic_count(
        police_user,
        started_at=moment + timedelta(minutes=5),
        tuk_count=2,
        cyclo_count=3,
    )
    _create_traffic_count(
        police_user,
        started_at=moment,
        location=(49.5, -18.16),
        tuk_count=4,
        cyclo_count=1,
    )
    cyclo = Vehicle.objects.create(
        owner=owner,
        registration_number="TM-720-CY91",
        type=VehicleType.CYCLO_POUSSE,
        status=Status.ACTIVE,
        declared_zone="centre",
    )
    _create_inspection(
        police_user,
        inspected_at=moment,
        location=(49.4001, -18.1501),
        vehicle=vehicle,
    )
    _create_inspection(
        police_user,
        inspected_at=moment + timedelta(minutes=1),
        location=(49.4002, -18.1502),
        vehicle=cyclo,
    )
    _create_inspection(
        police_user,
        inspected_at=moment,
        location=(49.5, -18.16),
    )

    client.force_authenticate(municipal_user)
    query = _period(today, today)
    traffic = client.get(
        "/api/v1/analytics/heatmap/",
        {**query, "source": "traffic_counts"},
    )
    inspections = client.get(
        "/api/v1/analytics/heatmap/",
        {**query, "source": "inspections"},
    )

    assert traffic.status_code == 200
    assert inspections.status_code == 200
    traffic_features = traffic.json()["features"]["features"]
    inspection_features = inspections.json()["features"]["features"]
    assert traffic_features == [
        {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [49.4, -18.15],
            },
            "properties": {
                "count": 25,
                "tuk_tuk": 14,
                "cyclo_pousse": 11,
                "unknown": 0,
            },
        },
        {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [49.5, -18.16],
            },
            "properties": {
                "count": 5,
                "tuk_tuk": 4,
                "cyclo_pousse": 1,
                "unknown": 0,
            },
        },
    ]
    assert inspection_features == [
        {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [49.4, -18.15],
            },
            "properties": {
                "count": 2,
                "tuk_tuk": 1,
                "cyclo_pousse": 1,
                "unknown": 0,
            },
        },
        {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [49.5, -18.16],
            },
            "properties": {
                "count": 1,
                "tuk_tuk": 0,
                "cyclo_pousse": 0,
                "unknown": 1,
            },
        },
    ]
    assert traffic.json()["source"] == "traffic_counts"
    assert inspections.json()["source"] == "inspections"


def test_heatmap_empty_source_and_invalid_query(client, municipal_user):
    client.force_authenticate(municipal_user)
    query = _period()
    response = client.get(
        "/api/v1/analytics/heatmap/",
        {**query, "source": "traffic_counts"},
    )
    assert response.status_code == 200
    assert response.json()["features"]["features"] == []

    response = client.get(
        "/api/v1/analytics/heatmap/",
        {**query, "source": "everything"},
    )
    assert response.status_code == 400


def test_anomalies_are_deterministic_paginated_and_date_filtered(
    client, municipal_user, owner, other_owner, make_vehicle
):
    first = make_vehicle(owner=owner, suffix=11)
    second = make_vehicle(owner=other_owner, suffix=12)
    duplicates = {
        "vehicles": [
            {
                "entity_type": "VEHICLE",
                "key": "TM720",
                "ids": [str(first.pk), str(second.pk)],
            }
        ],
        "documents": [],
        "assignments": [],
        "owners": [],
        "drivers": [],
    }

    client.force_authenticate(municipal_user)
    query = _period(page=1)
    with patch("apps.analytics.services.find_duplicate_records", return_value=duplicates):
        response = client.get("/api/v1/analytics/anomalies/", query)
        repeated = client.get("/api/v1/analytics/anomalies/", query)

    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 1
    assert data["next"] is None
    assert data["results"][0]["type"] == "DUPLICATE_REGISTRATION"
    assert data["results"][0]["reference_id"] == str(second.pk)
    assert data["results"][0]["status"] == "SUSPECTED"
    assert repeated.json()["results"][0]["id"] == data["results"][0]["id"]

    outside_period = _period(
        from_date=timezone.localdate() + timedelta(days=1),
        to_date=timezone.localdate() + timedelta(days=2),
    )
    with patch("apps.analytics.services.find_duplicate_records", return_value=duplicates):
        response = client.get("/api/v1/analytics/anomalies/", outside_period)
    assert response.status_code == 200
    assert response.json()["count"] == 0


def test_overlapping_assignment_and_shift_anomalies(
    client, municipal_user, owner_user, owner, vehicle, driver_user
):
    driver = Driver.objects.create(user=driver_user, status=Status.ACTIVE)
    first = Assignment.objects.create(
        vehicle=vehicle,
        driver=driver,
        starts_at=timezone.now() - timedelta(hours=2),
        created_by=owner_user,
    )
    second = Assignment.objects.create(
        vehicle=vehicle,
        driver=driver,
        starts_at=timezone.now() - timedelta(hours=1),
        created_by=owner_user,
    )
    Shift.objects.create(
        assignment=first,
        created_by=owner_user,
        started_at=timezone.now() - timedelta(minutes=20),
        overlap_detected=True,
    )

    client.force_authenticate(municipal_user)
    response = client.get(
        "/api/v1/analytics/anomalies/",
        _period(page=1),
    )

    assert response.status_code == 200
    anomaly_types = {item["type"] for item in response.json()["results"]}
    assert anomaly_types == {"OVERLAPPING_ASSIGNMENT", "OVERLAPPING_SHIFT"}
    assert response.json()["count"] == 2
    assert str(second.pk) in {
        item["reference_id"] for item in response.json()["results"]
    }


def test_traffic_summary_filters_dates_and_zone_without_extrapolation(
    client, decision_user, police_user
):
    today = timezone.localdate()
    start = _date_start(today)
    _create_traffic_count(
        police_user,
        started_at=start,
        tuk_count=4,
        cyclo_count=3,
        duration_minutes=5,
        zone="centre",
    )
    _create_traffic_count(
        police_user,
        started_at=start + timedelta(hours=1),
        tuk_count=2,
        cyclo_count=1,
        duration_minutes=10,
        zone="north",
    )
    _create_traffic_count(
        police_user,
        started_at=start + timedelta(days=1) - timedelta(microseconds=1),
        tuk_count=1,
        cyclo_count=1,
        duration_minutes=10,
        zone="centre",
    )
    _create_traffic_count(
        police_user,
        started_at=start + timedelta(days=1),
        tuk_count=100,
        cyclo_count=100,
        zone="centre",
    )
    _create_traffic_count(
        police_user,
        started_at=start - timedelta(seconds=1),
        tuk_count=99,
        cyclo_count=99,
        zone="centre",
    )

    client.force_authenticate(decision_user)
    response = client.get(
        "/api/v1/analytics/traffic/",
        _period(today, today, zone="CENTRE"),
    )
    assert response.status_code == 200
    assert response.json()["observations"] == 2
    assert response.json()["tuk_count"] == 5
    assert response.json()["cyclo_count"] == 4
    assert response.json()["observed_minutes"] == 15


def test_traffic_summary_empty_period_does_not_divide_by_zero(
    client, admin_user
):
    future = timezone.localdate() + timedelta(days=1)
    client.force_authenticate(admin_user)
    response = client.get(
        "/api/v1/analytics/traffic/",
        _period(future, future),
    )
    assert response.status_code == 200
    assert response.json()["observations"] == 0
    assert response.json()["tuk_count"] == 0
    assert response.json()["cyclo_count"] == 0
    assert response.json()["observed_minutes"] == 0


def test_quota_simulation_handles_zero_and_negative_difference(
    client, admin_user, owner, make_vehicle
):
    make_vehicle(owner=owner, suffix=21)
    make_vehicle(owner=owner, suffix=22)
    make_vehicle(owner=owner, suffix=23, status=Status.SUSPENDED)
    vehicle_count = Vehicle.objects.count()

    client.force_authenticate(admin_user)
    response = client.post(
        "/api/v1/analytics/simulation/",
        {"proposed_quota": 0},
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["current_active"] == 2
    assert response.json()["proposed_quota"] == 0
    assert response.json()["difference"] == -2
    assert Vehicle.objects.count() == vehicle_count

    response = client.post(
        "/api/v1/analytics/simulation/",
        {"proposed_quota": -1},
        format="json",
    )
    assert response.status_code == 400


def test_zero_active_quota_simulation_is_a_no_op(client, admin_user):
    client.force_authenticate(admin_user)
    response = client.post(
        "/api/v1/analytics/simulation/",
        {"proposed_quota": 0},
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["current_active"] == 0
    assert response.json()["difference"] == 0


def test_quota_simulation_filters_by_zone_case_insensitively(
    client, decision_user, owner, make_vehicle
):
    make_vehicle(owner=owner, suffix=31, zone="Centre")
    make_vehicle(owner=owner, suffix=32, zone="centre")
    make_vehicle(owner=owner, suffix=33, zone="Nord")
    make_vehicle(owner=owner, suffix=34, zone="centre", status=Status.SUSPENDED)
    vehicle_count = Vehicle.objects.count()

    client.force_authenticate(decision_user)
    scoped = client.post(
        "/api/v1/analytics/simulation/",
        {"proposed_quota": 1, "zone": " CENTRE "},
        format="json",
    )
    assert scoped.status_code == 200
    assert scoped.json()["zone"] == "CENTRE"
    assert scoped.json()["current_active"] == 2
    assert scoped.json()["difference"] == -1
    assert Vehicle.objects.count() == vehicle_count

    blank_zone = client.post(
        "/api/v1/analytics/simulation/",
        {"proposed_quota": 1, "zone": "   "},
        format="json",
    )
    assert blank_zone.status_code == 400


def test_analytics_permissions_are_municipal_only(
    client, owner_user, police_user, municipal_user
):
    client.force_authenticate(owner_user)
    assert (
        client.get("/api/v1/analytics/overview/", _period()).status_code == 403
    )

    client.force_authenticate(police_user)
    assert (
        client.post(
            "/api/v1/analytics/simulation/",
            {"proposed_quota": 1},
            format="json",
        ).status_code
        == 403
    )

    client.force_authenticate(municipal_user)
    assert client.get("/api/v1/analytics/overview/").status_code == 400


@pytest.mark.parametrize(
    "endpoint",
    [
        "/api/v1/analytics/overview/",
        "/api/v1/analytics/drivers/",
        "/api/v1/analytics/anomalies/",
        "/api/v1/analytics/traffic/",
        "/api/v1/analytics/inspection-frequency/",
    ],
)
def test_dashboard_endpoints_permissions_by_role(
    client,
    endpoint,
    municipal_user,
    decision_user,
    admin_user,
    police_user,
    driver_user,
):
    query = _period()

    unauthenticated = client.get(endpoint, query)
    assert unauthenticated.status_code == 401
    assert unauthenticated.json()["code"] == "AUTHENTICATION_ERROR"

    for denied_user in (police_user, driver_user):
        client.force_authenticate(denied_user)
        denied = client.get(endpoint, query)
        assert denied.status_code == 403
        assert denied.json()["code"] == "PERMISSION_DENIED"

    for allowed_user in (municipal_user, decision_user, admin_user):
        client.force_authenticate(allowed_user)
        allowed = client.get(endpoint, query)
        assert allowed.status_code == 200


@pytest.mark.parametrize(
    "endpoint",
    [
        "/api/v1/analytics/overview/",
        "/api/v1/analytics/drivers/",
        "/api/v1/analytics/anomalies/",
        "/api/v1/analytics/traffic/",
        "/api/v1/analytics/inspection-frequency/",
    ],
)
def test_dashboard_endpoints_reject_invalid_period(client, admin_user, endpoint):
    client.force_authenticate(admin_user)
    today = timezone.localdate()

    inverted = client.get(endpoint, _period(from_date=today, to_date=today - timedelta(days=1)))
    assert inverted.status_code == 400
    assert inverted.json()["code"] == "VALIDATION_ERROR"
    assert "to" in inverted.json()["details"]

    missing = client.get(endpoint)
    assert missing.status_code == 400
    assert missing.json()["code"] == "VALIDATION_ERROR"


def test_dashboard_endpoints_query_param_constraints(client, admin_user):
    client.force_authenticate(admin_user)

    for endpoint in ("/api/v1/analytics/overview/", "/api/v1/analytics/traffic/"):
        blank_zone = client.get(endpoint, _period(zone=""))
        assert blank_zone.status_code == 200

    anomalies_with_zone = client.get("/api/v1/analytics/anomalies/", _period(zone="centre"))
    assert anomalies_with_zone.status_code == 400
    assert anomalies_with_zone.json()["code"] == "VALIDATION_ERROR"


def test_dashboard_endpoints_empty_data_contract_and_types(client, decision_user):
    client.force_authenticate(decision_user)
    query = _period()

    overview = client.get("/api/v1/analytics/overview/", query)
    assert overview.status_code == 200
    overview_data = overview.json()
    assert set(overview_data) == {
        "period",
        "limitations",
        "active_vehicles",
        "compliant",
        "non_compliant",
        "unknown",
    }
    assert overview_data["period"] == query
    assert isinstance(overview_data["limitations"], list)
    assert all(isinstance(item, str) for item in overview_data["limitations"])
    assert all(
        isinstance(overview_data[key], int) and overview_data[key] == 0
        for key in ("active_vehicles", "compliant", "non_compliant", "unknown")
    )

    anomalies = client.get("/api/v1/analytics/anomalies/", query)
    assert anomalies.status_code == 200
    assert anomalies.json() == {
        "count": 0,
        "next": None,
        "previous": None,
        "results": [],
    }

    traffic = client.get("/api/v1/analytics/traffic/", query)
    assert traffic.status_code == 200
    traffic_data = traffic.json()
    assert set(traffic_data) == {
        "period",
        "limitations",
        "observations",
        "legacy_observations",
        "tuk_count",
        "cyclo_count",
        "observed_minutes",
        "traffic_levels",
    }
    assert traffic_data["period"] == query
    assert traffic_data["observations"] == 0
    assert traffic_data["legacy_observations"] == 0
    assert traffic_data["traffic_levels"] == {
        "FLUID": 0,
        "NORMAL": 0,
        "DENSE": 0,
        "BLOCKED": 0,
    }

    frequency = client.get("/api/v1/analytics/inspection-frequency/", query)
    assert frequency.status_code == 200
    assert frequency.json() == {
        "period": query,
        "limitations": [
            "Chaque contrôle enregistré compte une fois, y compris les contrôles non conformes.",
            "La zone provient du libellé déclaré au dossier du véhicule; le GPS reste disponible sur la carte des contrôles.",
            "Une association chauffeur-véhicule active n'est pas requise pour compter un contrôle.",
        ],
        "zones": [],
    }
    assert isinstance(traffic_data["limitations"], list)
    assert all(
        isinstance(traffic_data[key], int) and traffic_data[key] == 0
        for key in ("observations", "tuk_count", "cyclo_count", "observed_minutes")
    )


def test_driver_statistics_counts_compliance_assignments_and_zone(
    client, municipal_user, admin_user, owner, make_vehicle
):
    from apps.accounts.models import UserRole
    from apps.analytics.conftest import make_user

    today = timezone.localdate()
    now = timezone.now()
    centre_vehicle = make_vehicle(owner=owner, suffix=41, zone="Centre")
    nord_vehicle = make_vehicle(owner=owner, suffix=42, zone="Nord")

    driver_ok = Driver.objects.create(
        user=make_user("analytics-drv-ok@example.test", UserRole.DRIVER),
        status=Status.ACTIVE,
    )
    Document.objects.create(
        driver=driver_ok,
        type=DocumentType.DRIVER_LICENSE,
        expires_on=today + timedelta(days=30),
        file=f"registry/drv-{uuid4()}.pdf",
        status=Status.ACTIVE,
        uploaded_by=admin_user,
    )
    Assignment.objects.create(
        vehicle=centre_vehicle,
        driver=driver_ok,
        starts_at=now - timedelta(hours=2),
        created_by=admin_user,
    )

    driver_expired = Driver.objects.create(
        user=make_user("analytics-drv-exp@example.test", UserRole.DRIVER),
        status=Status.ACTIVE,
    )
    Document.objects.create(
        driver=driver_expired,
        type=DocumentType.DRIVER_LICENSE,
        expires_on=today - timedelta(days=1),
        file=f"registry/drv-{uuid4()}.pdf",
        status=Status.ACTIVE,
        uploaded_by=admin_user,
    )
    Assignment.objects.create(
        vehicle=nord_vehicle,
        driver=driver_expired,
        starts_at=now - timedelta(hours=3),
        ends_at=now - timedelta(hours=1),
        created_by=admin_user,
    )

    Driver.objects.create(
        user=make_user("analytics-drv-unk@example.test", UserRole.DRIVER),
        status=Status.ACTIVE,
    )
    Driver.objects.create(
        user=make_user("analytics-drv-pend@example.test", UserRole.DRIVER),
        status=Status.PENDING,
    )

    client.force_authenticate(municipal_user)
    overall = client.get("/api/v1/analytics/drivers/", _period(today, today))
    assert overall.status_code == 200
    assert overall.json()["active_drivers"] == 3
    assert overall.json()["assigned_drivers"] == 1
    assert overall.json()["compliant"] == 1
    assert overall.json()["non_compliant"] == 1
    assert overall.json()["unknown"] == 1

    centre = client.get(
        "/api/v1/analytics/drivers/", _period(today, today, zone="centre")
    )
    assert centre.status_code == 200
    assert centre.json()["active_drivers"] == 1
    assert centre.json()["assigned_drivers"] == 1
    assert centre.json()["compliant"] == 1
    assert centre.json()["non_compliant"] == 0
    assert centre.json()["unknown"] == 0
