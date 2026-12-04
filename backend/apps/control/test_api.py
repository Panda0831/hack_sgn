import base64
import json
from datetime import timedelta
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.utils import timezone

from apps.control.conftest import issue_driver_qr, issue_vehicle_qr
from apps.control.models import Inspection, QRCode
from apps.registry.models import Assignment, Status

pytestmark = pytest.mark.django_db


def _verify(client, vehicle_token, driver_token):
    return client.post(
        "/api/v1/qr/verify/",
        {"vehicle_token": vehicle_token, "driver_token": driver_token},
        format="json",
    )


def _inspection_payload(vehicle_token, driver_token, *, client_id=None, location=None):
    return {
        "client_id": str(client_id or uuid4()),
        "vehicle_token": vehicle_token,
        "driver_token": driver_token,
        "inspected_at": timezone.now().isoformat(),
        "location": location or {"type": "Point", "coordinates": [49.4, -18.15]},
    }


def test_qr_issue_read_and_permissions(
    client,
    owner_user,
    other_owner_user,
    driver_user,
    other_driver_user,
    agent_user,
    police_user,
    vehicle,
    driver,
):
    client.force_authenticate(owner_user)
    response = client.post(f"/api/v1/vehicles/{vehicle.pk}/qr/")
    assert response.status_code == 403

    qr = issue_vehicle_qr(client, agent_user, vehicle)
    assert qr["subject_type"] == "VEHICLE"
    assert qr["subject_id"] == str(vehicle.pk)
    assert qr["token"].startswith("v1.")

    client.force_authenticate(agent_user)
    assert client.post(f"/api/v1/vehicles/{vehicle.pk}/qr/").status_code == 409

    client.force_authenticate(owner_user)
    assert client.get(f"/api/v1/vehicles/{vehicle.pk}/qr/").status_code == 200
    client.force_authenticate(other_owner_user)
    assert client.get(f"/api/v1/vehicles/{vehicle.pk}/qr/").status_code == 404
    client.force_authenticate(police_user)
    assert client.get(f"/api/v1/vehicles/{vehicle.pk}/qr/").status_code == 403

    driver_qr = issue_driver_qr(client, agent_user, driver)
    assert driver_qr["subject_type"] == "DRIVER"
    assert driver_qr["subject_id"] == str(driver.pk)

    client.force_authenticate(driver_user)
    assert client.get(f"/api/v1/drivers/{driver.pk}/qr/").status_code == 200
    client.force_authenticate(other_driver_user)
    assert client.get(f"/api/v1/drivers/{driver.pk}/qr/").status_code == 404
    client.force_authenticate(owner_user)
    assert client.get(f"/api/v1/drivers/{driver.pk}/qr/").status_code == 404


def test_qr_requires_active_subject(
    client, agent_user, pending_vehicle, pending_driver
):
    client.force_authenticate(agent_user)
    assert client.post(f"/api/v1/vehicles/{pending_vehicle.pk}/qr/").status_code == 409
    assert client.post(f"/api/v1/drivers/{pending_driver.pk}/qr/").status_code == 409


def test_qr_revoke_and_reissue(
    client, agent_user, owner_user, vehicle, driver
):
    vehicle_qr = issue_vehicle_qr(client, agent_user, vehicle)
    driver_qr = issue_driver_qr(client, agent_user, driver)

    client.force_authenticate(agent_user)
    response = client.post(
        f"/api/v1/qr/{driver_qr['id']}/revoke/",
        {"reason": "Perte du support"},
        format="json",
    )
    assert response.status_code == 200
    revoked_at = response.json()["revoked_at"]
    assert revoked_at

    response = client.post(
        f"/api/v1/qr/{driver_qr['id']}/revoke/",
        {"reason": "Perte du support"},
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["revoked_at"] == revoked_at

    client.force_authenticate(owner_user)
    assert client.get(f"/api/v1/vehicles/{vehicle.pk}/qr/").status_code == 200

    client.force_authenticate(agent_user)
    assert client.post(f"/api/v1/drivers/{driver.pk}/qr/").status_code == 201
    assert QRCode.objects.filter(driver=driver).count() == 2
    assert vehicle_qr["id"] != driver_qr["id"]


def test_verify_compliant(
    client,
    agent_user,
    police_user,
    vehicle,
    driver,
    operating_permit,
    assignment,
):
    vehicle_qr = issue_vehicle_qr(client, agent_user, vehicle)
    driver_qr = issue_driver_qr(client, agent_user, driver)
    client.force_authenticate(police_user)

    response = _verify(client, vehicle_qr["token"], driver_qr["token"])
    assert response.status_code == 200
    data = response.json()
    assert data["result"] == "COMPLIANT"
    assert data["vehicle_id"] == str(vehicle.pk)
    assert data["driver_id"] == str(driver.pk)
    assert data["reason_codes"] == []
    assert data["checked_at"]


def test_verify_tampered_unknown_and_wrong_type(
    client, agent_user, police_user, owner_user, vehicle, driver, operating_permit, assignment
):
    vehicle_qr = issue_vehicle_qr(client, agent_user, vehicle)
    driver_qr = issue_driver_qr(client, agent_user, driver)
    client.force_authenticate(police_user)

    parts = vehicle_qr["token"].split(".")
    signature = parts[2]
    parts[2] = ("A" if signature[0] != "A" else "B") + signature[1:]
    tampered = ".".join(parts)
    response = _verify(client, tampered, driver_qr["token"])
    assert response.status_code == 200
    assert response.json()["result"] == "UNKNOWN"
    assert "INVALID_SIGNATURE" in response.json()["reason_codes"]

    response = _verify(client, "v1.invalid.signature", driver_qr["token"])
    assert response.status_code == 200
    assert response.json()["result"] == "UNKNOWN"

    response = _verify(client, driver_qr["token"], driver_qr["token"])
    assert response.status_code == 200
    assert response.json()["result"] == "UNKNOWN"
    assert "WRONG_SUBJECT_TYPE" in response.json()["reason_codes"]

    client.force_authenticate(owner_user)
    response = _verify(client, vehicle_qr["token"], driver_qr["token"])
    assert response.status_code == 403


def test_verify_revoked_inactive_and_assignment(
    client, agent_user, police_user, vehicle, driver, operating_permit, assignment
):
    vehicle_qr = issue_vehicle_qr(client, agent_user, vehicle)
    driver_qr = issue_driver_qr(client, agent_user, driver)

    client.force_authenticate(agent_user)
    client.post(
        f"/api/v1/qr/{driver_qr['id']}/revoke/",
        {"reason": "QR compromis"},
        format="json",
    )
    client.force_authenticate(police_user)
    response = _verify(client, vehicle_qr["token"], driver_qr["token"])
    assert response.status_code == 200
    assert response.json()["result"] == "NON_COMPLIANT"
    assert "REVOKED_QR" in response.json()["reason_codes"]

    client.force_authenticate(agent_user)
    driver_qr = issue_driver_qr(client, agent_user, driver)
    assignment.delete()
    client.force_authenticate(police_user)
    response = _verify(client, vehicle_qr["token"], driver_qr["token"])
    assert response.json()["result"] == "NON_COMPLIANT"
    assert "NO_ASSIGNMENT" in response.json()["reason_codes"]

    Assignment.objects.create(
        vehicle=vehicle,
        driver=driver,
        starts_at=timezone.now() - timedelta(hours=2),
        ends_at=timezone.now() - timedelta(hours=1),
        created_by=vehicle.owner.user,
    )
    response = _verify(client, vehicle_qr["token"], driver_qr["token"])
    assert response.json()["result"] == "NON_COMPLIANT"
    assert "ASSIGNMENT_EXPIRED" in response.json()["reason_codes"]

    vehicle.status = Status.SUSPENDED
    vehicle.save(update_fields=["status"])
    response = _verify(client, vehicle_qr["token"], driver_qr["token"])
    assert response.json()["result"] == "NON_COMPLIANT"
    assert "VEHICLE_INACTIVE" in response.json()["reason_codes"]


def test_verify_without_documents_is_non_compliant(
    client, agent_user, police_user, vehicle, driver, assignment
):
    vehicle_qr = issue_vehicle_qr(client, agent_user, vehicle)
    driver_qr = issue_driver_qr(client, agent_user, driver)
    client.force_authenticate(police_user)
    response = _verify(client, vehicle_qr["token"], driver_qr["token"])
    assert response.status_code == 200
    assert response.json()["result"] == "NON_COMPLIANT"
    assert "COMPLIANCE_UNKNOWN" in response.json()["reason_codes"]


def test_inspection_create_list_detail_permissions(
    client,
    police_user,
    other_police_user,
    agent_user,
    owner_user,
    vehicle,
    driver,
    operating_permit,
    assignment,
):
    vehicle_qr = issue_vehicle_qr(client, agent_user, vehicle)
    driver_qr = issue_driver_qr(client, agent_user, driver)
    payload = _inspection_payload(vehicle_qr["token"], driver_qr["token"])

    client.force_authenticate(police_user)
    response = client.post("/api/v1/inspections/", payload, format="json")
    assert response.status_code == 201, response.data
    data = response.json()
    assert data["client_id"] == payload["client_id"]
    assert data["result"] == "COMPLIANT"
    assert data["location"] == {"type": "Point", "coordinates": [49.4, -18.15]}

    response = client.get("/api/v1/inspections/")
    assert response.status_code == 200
    assert response.json()["count"] == 1

    inspection_id = data["id"]
    assert client.get(f"/api/v1/inspections/{inspection_id}/").status_code == 200

    client.force_authenticate(other_police_user)
    assert client.get("/api/v1/inspections/").json()["count"] == 0
    assert client.get(f"/api/v1/inspections/{inspection_id}/").status_code == 404

    client.force_authenticate(agent_user)
    assert client.get("/api/v1/inspections/").json()["count"] == 1
    assert client.get(f"/api/v1/inspections/{inspection_id}/").status_code == 200

    client.force_authenticate(owner_user)
    assert client.get("/api/v1/inspections/").status_code == 403


def test_inspection_rejects_invalid_position_and_future(
    client, agent_user, police_user, vehicle, driver, operating_permit, assignment
):
    vehicle_qr = issue_vehicle_qr(client, agent_user, vehicle)
    driver_qr = issue_driver_qr(client, agent_user, driver)
    client.force_authenticate(police_user)

    payload = _inspection_payload(
        vehicle_qr["token"],
        driver_qr["token"],
        location={"type": "Point", "coordinates": [49.4, 91]},
    )
    assert client.post("/api/v1/inspections/", payload, format="json").status_code == 400

    payload = _inspection_payload(vehicle_qr["token"], driver_qr["token"])
    payload["inspected_at"] = (timezone.now() + timedelta(hours=1)).isoformat()
    assert client.post("/api/v1/inspections/", payload, format="json").status_code == 400


def test_sync_pull(
    client, police_user, owner_user, agent_user, vehicle, driver, assignment
):
    issue_vehicle_qr(client, agent_user, vehicle)
    issue_driver_qr(client, agent_user, driver)

    client.force_authenticate(police_user)
    response = client.get("/api/v1/sync/pull/")
    assert response.status_code == 200
    data = response.json()
    assert data["snapshot_at"]
    assert data["max_age_seconds"] == 86400
    assert data["vehicles"][0]["id"] == str(vehicle.pk)
    assert data["vehicles"][0]["is_compliant"] is None
    assert data["drivers"][0]["id"] == str(driver.pk)
    assert data["assignments"][0]["id"] == str(assignment.pk)
    assert data["revoked_qr_ids"] == []
    assert len(data["public_keys"]) == 1
    assert data["public_keys"][0]["kid"] == "test"

    client.force_authenticate(owner_user)
    assert client.get("/api/v1/sync/pull/").status_code == 403


def test_sync_push_idempotency_conflict_and_rejected(
    client, police_user, agent_user, vehicle, driver, operating_permit, assignment
):
    vehicle_qr = issue_vehicle_qr(client, agent_user, vehicle)
    driver_qr = issue_driver_qr(client, agent_user, driver)
    client_id = uuid4()
    payload = _inspection_payload(
        vehicle_qr["token"], driver_qr["token"], client_id=client_id
    )

    client.force_authenticate(police_user)
    response = client.post(
        "/api/v1/sync/push/", {"items": [payload]}, format="json"
    )
    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["status"] == "ACCEPTED"
    assert result["inspection_id"]
    inspection_id = result["inspection_id"]

    response = client.post(
        "/api/v1/sync/push/", {"items": [payload]}, format="json"
    )
    result = response.json()["results"][0]
    assert result["status"] == "DUPLICATE"
    assert result["inspection_id"] == inspection_id

    conflict = {
        **payload,
        "location": {"type": "Point", "coordinates": [49.5, -18.16]},
    }
    response = client.post(
        "/api/v1/sync/push/", {"items": [conflict]}, format="json"
    )
    result = response.json()["results"][0]
    assert result["status"] == "CONFLICT"
    assert result["reason_code"] == "CLIENT_ID_CONFLICT"

    rejected = {
        **payload,
        "client_id": str(uuid4()),
        "location": {"type": "Point", "coordinates": [200, -18.15]},
    }
    response = client.post(
        "/api/v1/sync/push/", {"items": [rejected]}, format="json"
    )
    result = response.json()["results"][0]
    assert result["status"] == "REJECTED"
    assert Inspection.objects.count() == 1


def test_qr_token_contains_no_personal_data(
    client, agent_user, vehicle, driver, owner, driver_user
):
    owner.first_name = "Alice"
    owner.last_name = "Secret"
    owner.phone = "+261340000000"
    owner.save(update_fields=["first_name", "last_name", "phone"])
    driver.first_name = "Bob"
    driver.last_name = "Hidden"
    driver.phone = "+261340000001"
    driver.save(update_fields=["first_name", "last_name", "phone"])

    qr = issue_vehicle_qr(client, agent_user, vehicle)
    payload_b64 = qr["token"].split(".")[1]
    payload = json.loads(
        base64.urlsafe_b64decode(payload_b64 + "=" * (-len(payload_b64) % 4))
    )
    assert set(payload) == {"v", "jti", "sub", "typ", "iat", "kid"}
    assert vehicle.registration_number not in qr["token"]
    assert owner.first_name not in qr["token"]
    assert owner.phone not in qr["token"]
    assert driver.first_name not in qr["token"]


def test_missing_signing_key_returns_503(
    client, settings, agent_user, vehicle
):
    settings.CONTROL_QR_KEYS = ""
    client.force_authenticate(agent_user)
    response = client.post(f"/api/v1/vehicles/{vehicle.pk}/qr/")
    assert response.status_code == 503


def test_key_rotation_keeps_old_tokens_verifiable(
    client,
    settings,
    agent_user,
    police_user,
    vehicle,
    driver,
    operating_permit,
    assignment,
):
    old_vehicle_qr = issue_vehicle_qr(client, agent_user, vehicle)
    old_driver_qr = issue_driver_qr(client, agent_user, driver)

    private_key = Ed25519PrivateKey.generate()
    seed = private_key.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    keys = json.loads(settings.CONTROL_QR_KEYS)
    keys["rotated"] = base64.urlsafe_b64encode(seed).decode().rstrip("=")
    settings.CONTROL_QR_KEYS = json.dumps(keys)
    settings.CONTROL_QR_ACTIVE_KID = "rotated"

    client.force_authenticate(police_user)
    response = _verify(client, old_vehicle_qr["token"], old_driver_qr["token"])
    assert response.json()["result"] == "COMPLIANT"

    client.force_authenticate(agent_user)
    client.post(
        f"/api/v1/qr/{old_driver_qr['id']}/revoke/",
        {"reason": "Rotation de clé"},
        format="json",
    )
    new_driver_qr = issue_driver_qr(client, agent_user, driver)
    payload_b64 = new_driver_qr["token"].split(".")[1]
    payload = json.loads(
        base64.urlsafe_b64decode(payload_b64 + "=" * (-len(payload_b64) % 4))
    )
    assert payload["kid"] == "rotated"

    client.force_authenticate(police_user)
    response = client.get("/api/v1/sync/pull/")
    assert response.status_code == 200
    assert {key["kid"] for key in response.json()["public_keys"]} == {
        "test",
        "rotated",
    }


def test_sync_pull_exposes_cache_limit_and_revocations(
    client, agent_user, police_user, vehicle, driver
):
    vehicle_qr = issue_vehicle_qr(client, agent_user, vehicle)
    driver_qr = issue_driver_qr(client, agent_user, driver)
    client.force_authenticate(agent_user)
    client.post(
        f"/api/v1/qr/{vehicle_qr['id']}/revoke/",
        {"reason": "Contrôle de révocation"},
        format="json",
    )

    client.force_authenticate(police_user)
    response = client.get("/api/v1/sync/pull/")
    assert response.status_code == 200
    data = response.json()
    assert data["max_age_seconds"] == 86400
    assert vehicle_qr["id"] in data["revoked_qr_ids"]

    response = _verify(client, vehicle_qr["token"], driver_qr["token"])
    assert response.json()["result"] == "NON_COMPLIANT"
    assert "REVOKED_QR" in response.json()["reason_codes"]

    response = _verify(client, "v1.unknown.unknown", driver_qr["token"])
    assert response.json()["result"] == "UNKNOWN"
