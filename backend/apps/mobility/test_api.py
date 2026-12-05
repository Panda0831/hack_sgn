from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from django.contrib.gis.geos import Point
from django.db import close_old_connections
from django.utils import timezone

from apps.control.models import Inspection, InspectionResult
from apps.mobility.models import Shift, TrafficCount
from apps.mobility.services import aggregate_traffic_counts, start_shift
from apps.registry.models import Assignment

pytestmark = pytest.mark.django_db


def _shift_start_payload(assignment, started_at=None):
    return {
        "assignment_id": str(assignment.pk),
        "started_at": (started_at or timezone.now()).isoformat(),
    }


def _traffic_count_payload(**overrides):
    payload = {
        "started_at": timezone.now().isoformat(),
        "duration_minutes": 5,
        "tuk_count": 12,
        "cyclo_count": 8,
        "zone": "CENTRE",
        "location": {"type": "Point", "coordinates": [49.4, -18.15]},
    }
    return {**payload, **overrides}


def test_shift_start_and_list_are_scoped(
    client,
    owner_user,
    other_owner_user,
    driver_user,
    other_driver_user,
    municipal_agent_user,
    assignment,
):
    started_at = timezone.now() - timedelta(minutes=5)

    client.force_authenticate(driver_user)
    response = client.post(
        "/api/v1/shifts/start/",
        _shift_start_payload(assignment, started_at),
        format="json",
    )
    assert response.status_code == 201, response.data
    data = response.json()
    assert set(data) == {
        "id",
        "assignment_id",
        "started_at",
        "ended_at",
        "overlap_detected",
    }
    assert data["assignment_id"] == str(assignment.pk)
    assert data["ended_at"] is None
    assert data["overlap_detected"] is False

    client.force_authenticate(owner_user)
    assert client.get("/api/v1/shifts/").json()["count"] == 1

    client.force_authenticate(other_owner_user)
    assert client.get("/api/v1/shifts/").json()["count"] == 0
    assert (
        client.post(
            "/api/v1/shifts/start/",
            _shift_start_payload(assignment),
            format="json",
        ).status_code
        == 404
    )

    client.force_authenticate(other_driver_user)
    assert client.get("/api/v1/shifts/").json()["count"] == 0

    client.force_authenticate(municipal_agent_user)
    assert client.get("/api/v1/shifts/").json()["count"] == 1
    assert client.post("/api/v1/shifts/start/", {}, format="json").status_code == 403


def test_vehicle_owner_can_start_shift_for_their_active_assignment(
    client, owner_user, assignment
):
    client.force_authenticate(owner_user)
    response = client.post(
        "/api/v1/shifts/start/",
        _shift_start_payload(assignment),
        format="json",
    )
    assert response.status_code == 201, response.data
    assert Shift.objects.get(pk=response.json()["id"]).created_by == owner_user


def test_overlap_is_reported_without_rejecting_optional_shift(
    client, driver_user, assignment
):
    started_at = timezone.now() - timedelta(minutes=10)
    client.force_authenticate(driver_user)
    first = client.post(
        "/api/v1/shifts/start/",
        _shift_start_payload(assignment, started_at),
        format="json",
    )
    second = client.post(
        "/api/v1/shifts/start/",
        _shift_start_payload(assignment, started_at + timedelta(minutes=1)),
        format="json",
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert second.json()["overlap_detected"] is True

    ended_at = timezone.now()
    response = client.post(
        "/api/v1/shifts/end/",
        {"shift_id": second.json()["id"], "ended_at": ended_at.isoformat()},
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["overlap_detected"] is True
    assert Shift.objects.filter(overlap_detected=True).count() == 2


@pytest.mark.django_db(transaction=True)
def test_concurrent_starts_on_same_vehicle_report_overlap(
    assignment,
    compliant_other_driver,
    owner_user,
    driver_user,
):
    second_assignment = Assignment.objects.create(
        vehicle=assignment.vehicle,
        driver=compliant_other_driver,
        starts_at=assignment.starts_at + timedelta(minutes=1),
        created_by=owner_user,
    )
    barrier = Barrier(2)
    started_at = timezone.now() - timedelta(minutes=1)

    def create_shift(actor, assignment_id):
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            shift = start_shift(
                actor=actor,
                assignment_id=assignment_id,
                started_at=started_at,
            )
            return shift.pk, shift.overlap_detected
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda args: create_shift(*args),
                (
                    (driver_user, assignment.pk),
                    (compliant_other_driver.user, second_assignment.pk),
                ),
            )
        )

    assert len(results) == 2
    assert any(overlap_detected for _, overlap_detected in results)
    assert Shift.objects.count() == 2


def test_shift_end_validates_time_and_is_single_use(
    client, owner_user, assignment
):
    started_at = timezone.now() - timedelta(minutes=10)
    shift = Shift.objects.create(
        assignment=assignment,
        created_by=owner_user,
        started_at=started_at,
    )
    client.force_authenticate(owner_user)

    response = client.post(
        "/api/v1/shifts/end/",
        {
            "shift_id": str(shift.pk),
            "ended_at": (started_at - timedelta(seconds=1)).isoformat(),
        },
        format="json",
    )
    assert response.status_code == 400
    assert Shift.objects.get(pk=shift.pk).ended_at is None

    ended_at = timezone.now()
    response = client.post(
        "/api/v1/shifts/end/",
        {"shift_id": str(shift.pk), "ended_at": ended_at.isoformat()},
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["ended_at"]

    response = client.post(
        "/api/v1/shifts/end/",
        {"shift_id": str(shift.pk), "ended_at": timezone.now().isoformat()},
        format="json",
    )
    assert response.status_code == 409


def test_shift_requires_an_active_assignment_and_does_not_require_checkins(
    client, driver_user, owner_user, assignment, other_driver, vehicle
):
    client.force_authenticate(driver_user)
    assert client.get("/api/v1/shifts/").json()["count"] == 0

    future_assignment = Assignment.objects.create(
        vehicle=vehicle,
        driver=other_driver,
        starts_at=timezone.now() + timedelta(hours=1),
        created_by=owner_user,
    )
    client.force_authenticate(other_driver.user)
    response = client.post(
        "/api/v1/shifts/start/",
        _shift_start_payload(future_assignment),
        format="json",
    )
    assert response.status_code == 409


def test_shift_access_does_not_leak_other_drivers_data(
    client, other_driver_user, assignment, owner_user, other_owner_user
):
    shift = Shift.objects.create(
        assignment=assignment,
        created_by=owner_user,
        started_at=timezone.now() - timedelta(minutes=5),
    )
    client.force_authenticate(other_driver_user)
    response = client.post(
        "/api/v1/shifts/end/",
        {"shift_id": str(shift.pk), "ended_at": timezone.now().isoformat()},
        format="json",
    )
    assert response.status_code == 404

    client.force_authenticate(other_owner_user)
    assert (
        client.post(
            "/api/v1/shifts/end/",
            {"shift_id": str(shift.pk), "ended_at": timezone.now().isoformat()},
            format="json",
        ).status_code
        == 404
    )
    assert Shift.objects.get(pk=shift.pk).ended_at is None


def test_traffic_count_create_read_and_aggregate(
    client,
    police_user,
    municipal_agent_user,
    decision_maker_user,
    owner_user,
):
    client.force_authenticate(owner_user)
    assert client.get("/api/v1/traffic-counts/").status_code == 403

    client.force_authenticate(police_user)
    empty = client.get("/api/v1/traffic-counts/")
    assert empty.status_code == 200
    assert empty.json()["count"] == 0
    assert aggregate_traffic_counts() == {
        "count": 0,
        "duration_minutes": 0,
        "tuk_count": 0,
        "cyclo_count": 0,
    }

    first_payload = _traffic_count_payload()
    first = client.post(
        "/api/v1/traffic-counts/", first_payload, format="json"
    )
    assert first.status_code == 201, first.data
    assert set(first.json()) == {
        "id",
        "started_at",
        "duration_minutes",
        "tuk_count",
        "cyclo_count",
        "traffic_level",
        "note",
        "zone",
        "location",
    }
    assert first.json()["location"] == {
        "type": "Point",
        "coordinates": [49.4, -18.15],
    }
    assert first.json()["zone"] == "centre"

    client.force_authenticate(municipal_agent_user)
    second = client.post(
        "/api/v1/traffic-counts/",
        _traffic_count_payload(
            started_at=(timezone.now() - timedelta(minutes=15)).isoformat(),
            duration_minutes=10,
            tuk_count=3,
            cyclo_count=2,
            zone="NORTH",
        ),
        format="json",
    )
    assert second.status_code == 201

    client.force_authenticate(decision_maker_user)
    listed = client.get("/api/v1/traffic-counts/")
    assert listed.status_code == 200
    assert listed.json()["count"] == 2

    totals = aggregate_traffic_counts()
    assert totals == {
        "count": 2,
        "duration_minutes": 15,
        "tuk_count": 15,
        "cyclo_count": 10,
    }
    assert aggregate_traffic_counts(zone="CENTRE") == {
        "count": 1,
        "duration_minutes": 5,
        "tuk_count": 12,
        "cyclo_count": 8,
    }
    assert TrafficCount.objects.count() == 2


def test_traffic_count_zone_remains_optional_for_existing_clients(
    client, police_user
):
    payload = _traffic_count_payload()
    payload.pop("zone")
    client.force_authenticate(police_user)
    response = client.post("/api/v1/traffic-counts/", payload, format="json")
    assert response.status_code == 201
    assert response.json()["zone"] == ""


@pytest.mark.parametrize("duration", [5, 10, 15])
def test_traffic_count_accepts_only_supported_durations(
    client, police_user, duration
):
    client.force_authenticate(police_user)
    response = client.post(
        "/api/v1/traffic-counts/",
        _traffic_count_payload(duration_minutes=duration),
        format="json",
    )
    assert response.status_code == 201


@pytest.mark.parametrize(
    "overrides",
    [
        {"duration_minutes": 20},
        {"tuk_count": -1},
        {"cyclo_count": -1},
        {"location": {"type": "Point", "coordinates": [49.4, 91]}},
        {"location": {"type": "Point", "coordinates": [181, -18.15]}},
        {"location": {"type": "LineString", "coordinates": [[49, -18], [50, -19]]}},
        {"location": {"type": "Point", "coordinates": ["NaN", -18.15]}},
    ],
)
def test_traffic_count_rejects_invalid_values(client, police_user, overrides):
    client.force_authenticate(police_user)
    response = client.post(
        "/api/v1/traffic-counts/",
        _traffic_count_payload(**overrides),
        format="json",
    )
    assert response.status_code == 400
    assert TrafficCount.objects.count() == 0


def test_traffic_count_only_police_and_municipal_agents_can_write(
    client, owner_user, decision_maker_user
):
    for user in (owner_user, decision_maker_user):
        client.force_authenticate(user)
        assert (
            client.post(
                "/api/v1/traffic-counts/",
                _traffic_count_payload(),
                format="json",
            ).status_code
            == 403
        )


def test_traffic_aggregation_filters_started_at_window(client, police_user):
    client.force_authenticate(police_user)
    now = timezone.now()
    for minutes_ago, count in ((30, 2), (10, 5)):
        response = client.post(
            "/api/v1/traffic-counts/",
            _traffic_count_payload(
                started_at=(now - timedelta(minutes=minutes_ago)).isoformat(),
                tuk_count=count,
            ),
            format="json",
        )
        assert response.status_code == 201

    totals = aggregate_traffic_counts(
        started_from=now - timedelta(minutes=20),
        started_before=now,
    )
    assert totals["count"] == 1
    assert totals["tuk_count"] == 5


def test_traffic_counts_are_distinct_from_control_inspections(police_user):
    Inspection.objects.create(
        client_id=uuid4(),
        agent=police_user,
        inspected_at=timezone.now(),
        location=Point(49.4, -18.15, srid=4326),
        result=InspectionResult.UNKNOWN,
        reason_codes=[],
        payload_hash="a" * 64,
    )
    assert Inspection.objects.count() == 1
    assert aggregate_traffic_counts() == {
        "count": 0,
        "duration_minutes": 0,
        "tuk_count": 0,
        "cyclo_count": 0,
    }


def test_shift_actor_is_taken_from_authentication_not_payload(
    client, owner_user, assignment
):
    client.force_authenticate(owner_user)
    response = client.post(
        "/api/v1/shifts/start/",
        {
            **_shift_start_payload(assignment),
            "created_by": str(uuid4()),
        },
        format="json",
    )
    assert response.status_code == 400
    assert Shift.objects.count() == 0
