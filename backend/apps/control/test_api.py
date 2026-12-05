import base64
import json
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.control.conftest import issue_driver_qr, issue_vehicle_qr
from apps.control.models import (
    AuthorityReport,
    AuthorityReportEvidence,
    Inspection,
    InspectionResult,
    QRCode,
)
from apps.registry.models import Assignment, Status

pytestmark = pytest.mark.django_db


@pytest.fixture
def private_media(tmp_path, monkeypatch):
    from apps.registry import storage

    monkeypatch.setattr(storage.private_storage, "_location", str(tmp_path))
    for attribute in ("location", "base_location", "base_url"):
        storage.private_storage.__dict__.pop(attribute, None)
    yield tmp_path
    for attribute in ("location", "base_location", "base_url"):
        storage.private_storage.__dict__.pop(attribute, None)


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
    driver_identity,
    driver_capacity,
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


def test_fraud_evidence_flags_a_qr_seen_far_away_within_minutes(
    client, agent_user, police_user, vehicle, driver
):
    from django.contrib.gis.geos import Point

    from apps.control.services import collect_fraud_evidence

    vehicle_qr = issue_vehicle_qr(client, agent_user, vehicle)
    driver_qr = issue_driver_qr(client, agent_user, driver)
    observed_at = timezone.now()
    Inspection.objects.create(
        client_id=uuid4(),
        vehicle=vehicle,
        driver=driver,
        vehicle_qr_id=vehicle_qr["id"],
        driver_qr_id=driver_qr["id"],
        agent=police_user,
        inspected_at=observed_at - timedelta(minutes=1),
        location=Point(48.0, -18.5, srid=4326),
        result=InspectionResult.COMPLIANT,
        reason_codes=[],
        payload_hash="a" * 64,
    )

    evidence = collect_fraud_evidence(
        vehicle_id=vehicle.pk,
        driver_id=driver.pk,
        location=Point(49.4, -18.15, srid=4326),
        observed_at=observed_at,
    )

    assert "POSSIBLE_QR_COPY" in {item["code"] for item in evidence["findings"]}
    assert evidence["severity"] == "HIGH"
    assert evidence["qr_reuse_candidates"][0]["minutes_apart"] == 1


def test_fraud_evidence_detects_exact_document_reuse(vehicle, driver, owner_user):
    from apps.control.services import collect_fraud_evidence
    from apps.registry.models import Document, DocumentType

    checksum = "e" * 64
    Document.objects.create(
        vehicle=vehicle,
        type=DocumentType.INSURANCE,
        expires_on=timezone.localdate() + timedelta(days=30),
        file="registry/first.pdf",
        file_checksum_sha256=checksum,
        status=Status.ACTIVE,
        uploaded_by=owner_user,
    )
    Document.objects.create(
        driver=driver,
        type=DocumentType.IDENTITY_CARD,
        expires_on=timezone.localdate() + timedelta(days=30),
        file="registry/reused.pdf",
        file_checksum_sha256=checksum,
        status=Status.ACTIVE,
        uploaded_by=owner_user,
    )

    evidence = collect_fraud_evidence(
        vehicle_id=vehicle.pk,
        observed_at=timezone.now(),
    )

    assert "REUSED_DOCUMENT_FILE" in {item["code"] for item in evidence["findings"]}


def test_verify_detects_revoked_qr_and_missing_assignment(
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
    assert "NO_ACTIVE_ASSIGNMENT" in response.json()["reason_codes"]

    Assignment.objects.create(
        vehicle=vehicle,
        driver=driver,
        starts_at=timezone.now() - timedelta(hours=2),
        ends_at=timezone.now() - timedelta(hours=1),
        created_by=vehicle.owner.user,
    )
    response = _verify(client, vehicle_qr["token"], driver_qr["token"])
    assert response.json()["result"] == "NON_COMPLIANT"
    assert "NO_ACTIVE_ASSIGNMENT" in response.json()["reason_codes"]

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
    driver_identity,
    driver_capacity,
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


def test_public_driver_qr_returns_only_approved_identity_fields(
    client, agent_user, driver
):
    driver.first_name = "Mina"
    driver.last_name = "Rabe"
    driver.phone = "+261340000001"
    driver.cin = "CIN-SECRET"
    driver.address = "Adresse privée"
    driver.save(update_fields=["first_name", "last_name", "phone", "cin", "address"])
    qr = issue_driver_qr(client, agent_user, driver)

    response = client.get(f"/api/v1/qr/public/driver/{qr['token']}/")

    assert response.status_code == 200
    assert response.json() == {
        "subject_type": "DRIVER",
        "valid": True,
        "status": "VALID",
        "name": "Mina Rabe",
        "photo_url": None,
        "registration_number": None,
        "vehicle_type": None,
        "is_compliant": None,
    }
    assert "phone" not in response.json()
    assert "CIN-SECRET" not in response.content.decode()


def test_public_qr_image_encodes_the_client_verification_page(
    client, settings, agent_user, driver, monkeypatch
):
    qr = issue_driver_qr(client, agent_user, driver)
    settings.PUBLIC_QR_BASE_URL = "https://mobi.example"
    client.force_authenticate(agent_user)
    encoded_urls = []

    class FakeQR:
        def save(self, output, **kwargs):
            output.write(b"<svg></svg>")

    monkeypatch.setattr(
        "apps.control.api.segno.make_qr",
        lambda value, **kwargs: encoded_urls.append(value) or FakeQR(),
    )

    response = client.get(f"/api/v1/drivers/{driver.pk}/qr/image/")

    assert response.status_code == 200
    assert response["Content-Type"] == "image/svg+xml"
    assert encoded_urls == [f"https://mobi.example/verifier/driver/{qr['token']}"]


def test_invalid_public_qr_is_a_safe_json_result(client):
    response = client.get("/api/v1/qr/public/driver/not-a-signed-token/")

    assert response.status_code == 200
    assert response.json()["status"] == "INVALID"
    assert response.json()["name"] is None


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
    driver_identity,
    driver_capacity,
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


def test_authority_report_manual_workflow_never_sanctions_automatically(
    client, police_user, other_police_user, agent_user, owner_user, vehicle
):
    payload = {
        "client_id": str(uuid4()),
        "target_type": "VEHICLE",
        "target_id": str(vehicle.pk),
        "reason_code": "QR",
        "description": "Le QR est illisible.",
        "location": {"type": "Point", "coordinates": [49.4, -18.15]},
    }
    client.force_authenticate(police_user)
    created = client.post("/api/v1/authority-reports/", payload, format="json")
    assert created.status_code == 201
    report_id = created.json()["id"]
    assert created.json()["status"] == "SUBMITTED"
    assert AuthorityReport.objects.get(pk=report_id).reporter == police_user

    client.force_authenticate(other_police_user)
    assert client.get(f"/api/v1/authority-reports/{report_id}/").status_code == 404

    client.force_authenticate(agent_user)
    assert client.get("/api/v1/authority-reports/").json()["count"] == 1
    taken = client.post(
        f"/api/v1/authority-reports/{report_id}/take/", {}, format="json"
    )
    assert taken.status_code == 200
    assert taken.json()["status"] == "IN_REVIEW"
    decided = client.post(
        f"/api/v1/authority-reports/{report_id}/decision/",
        {"decision": "CONFIRM", "reason": "QR à remplacer."},
        format="json",
    )
    assert decided.status_code == 200
    assert decided.json()["status"] == "CONFIRMED"
    vehicle.refresh_from_db()
    assert vehicle.status == Status.ACTIVE

    client.force_authenticate(owner_user)
    denied = client.post("/api/v1/authority-reports/", payload, format="json")
    assert denied.status_code == 403


def test_authority_report_attaches_matching_fraud_run_and_limits_contacts(
    client, police_user, agent_user, owner, vehicle, driver
):
    from apps.ai_agents.models import AgentName, AgentRun, AgentRunStatus

    owner.phone = "+261340000001"
    owner.first_name = "Tiana"
    owner.last_name = "Rabe"
    owner.save(update_fields=("phone", "first_name", "last_name"))
    driver.phone = "+261340000002"
    driver.first_name = "Mamy"
    driver.last_name = "Solo"
    driver.save(update_fields=("phone", "first_name", "last_name"))
    run = AgentRun.objects.create(
        user=police_user,
        agent=AgentName.FRAUD,
        status=AgentRunStatus.SUCCEEDED,
        answer="Une anomalie doit être vérifiée.",
        request_data={
            "vehicle_id": str(vehicle.pk),
            "driver_id": str(driver.pk),
            "severity": "HIGH",
            "findings": [
                {
                    "code": "POSSIBLE_QR_COPY",
                    "severity": "HIGH",
                    "title": "QR à vérifier",
                    "detail": "Deux contrôles proches dans le temps sont éloignés.",
                }
            ],
        },
    )
    payload = {
        "client_id": str(uuid4()),
        "target_type": "VEHICLE",
        "target_id": str(vehicle.pk),
        "context_vehicle_id": str(vehicle.pk),
        "context_driver_id": str(driver.pk),
        "fraud_run_id": str(run.pk),
        "observed_at": timezone.now().isoformat(),
        "reason_code": "QR",
        "description": "Contrôles éloignés dans le temps.",
        "location": {"type": "Point", "coordinates": [49.4, -18.15]},
    }

    client.force_authenticate(police_user)
    created = client.post("/api/v1/authority-reports/", payload, format="json")
    assert created.status_code == 201
    assert created.json()["fraud_analysis_status"] == "READY"
    assert created.json()["fraud_severity"] == "HIGH"
    assert created.json()["contact_details"] is None

    client.force_authenticate(agent_user)
    municipal_view = client.get("/api/v1/authority-reports/").json()["results"][0]
    assert municipal_view["fraud_analysis"]["run_id"] == str(run.pk)
    assert municipal_view["contact_details"]["driver"]["phone"] == "+261340000002"
    assert municipal_view["contact_details"]["owner"]["phone"] == "+261340000001"

    mismatch = {**payload, "client_id": str(uuid4()), "target_id": str(uuid4())}
    client.force_authenticate(police_user)
    invalid = client.post("/api/v1/authority-reports/", mismatch, format="json")
    assert invalid.status_code == 404


def test_authority_report_queues_analysis_when_no_scan_run_is_attached(
    client, police_user, vehicle, driver, django_capture_on_commit_callbacks
):
    payload = {
        "client_id": str(uuid4()),
        "target_type": "VEHICLE",
        "target_id": str(vehicle.pk),
        "context_vehicle_id": str(vehicle.pk),
        "context_driver_id": str(driver.pk),
        "observed_at": timezone.now().isoformat(),
        "reason_code": "DUPLICATE",
        "description": "Une anomalie est à vérifier.",
        "location": {"type": "Point", "coordinates": [49.4, -18.15]},
    }
    client.force_authenticate(police_user)
    with patch("apps.ai_agents.tasks.analyze_authority_report_fraud.delay") as enqueue:
        with django_capture_on_commit_callbacks(execute=True):
            response = client.post(
                "/api/v1/authority-reports/",
                payload,
                format="json",
            )
    assert response.status_code == 201
    assert response.json()["fraud_analysis_status"] == "PENDING"
    enqueue.assert_called_once_with(response.json()["id"])


def test_sync_push_reports_is_idempotent_and_reports_conflicts(
    client, police_user, vehicle
):
    payload = {
        "client_id": str(uuid4()),
        "target_type": "VEHICLE",
        "target_id": str(vehicle.pk),
        "reason_code": "DUPLICATE",
        "description": "Plaque suspecte.",
        "location": {"type": "Point", "coordinates": [49.4, -18.15]},
    }
    client.force_authenticate(police_user)
    response = client.post(
        "/api/v1/sync/push/", {"reports": [payload]}, format="json"
    )
    assert response.status_code == 200
    result = response.json()["report_results"][0]
    assert result["status"] == "ACCEPTED"
    report_id = result["report_id"]
    assert response.json()["results"] == []

    replay = client.post(
        "/api/v1/sync/push/", {"reports": [payload]}, format="json"
    )
    result = replay.json()["report_results"][0]
    assert result["status"] == "DUPLICATE"
    assert result["report_id"] == report_id

    conflict = {**payload, "description": "Contenu modifié hors ligne."}
    response = client.post(
        "/api/v1/sync/push/", {"reports": [conflict]}, format="json"
    )
    result = response.json()["report_results"][0]
    assert result["status"] == "CONFLICT"
    assert result["reason_code"] == "CLIENT_ID_CONFLICT"
    assert AuthorityReport.objects.count() == 1


def test_authority_report_evidence_is_private_and_limited(
    client, police_user, vehicle, other_police_user, private_media
):
    payload = {
        "client_id": str(uuid4()),
        "target_type": "VEHICLE",
        "target_id": str(vehicle.pk),
        "reason_code": "DOCUMENT",
        "description": "Document illisible.",
        "location": {"type": "Point", "coordinates": [49.4, -18.15]},
    }
    client.force_authenticate(police_user)
    created = client.post("/api/v1/authority-reports/", payload, format="json")
    report_id = created.json()["id"]
    evidence_url = f"/api/v1/authority-reports/{report_id}/evidence/"

    client.force_authenticate(other_police_user)
    denied = client.post(
        evidence_url,
        {"files": [SimpleUploadedFile("proof.pdf", b"%PDF-1.4\nprivate")]},
        format="multipart",
    )
    assert denied.status_code == 404

    client.force_authenticate(police_user)
    first = SimpleUploadedFile("proof.pdf", b"%PDF-1.4\none")
    uploaded = client.post(
        evidence_url,
        {"files": [first]},
        format="multipart",
    )
    assert uploaded.status_code == 201
    assert uploaded.json()["evidence_count"] == 1
    evidence = AuthorityReportEvidence.objects.get(report_id=report_id)
    assert evidence.file.path.startswith(str(private_media))
    with pytest.raises(ValueError):
        evidence.file.storage.url(evidence.file.name)

    duplicate = client.post(
        evidence_url,
        {"files": [SimpleUploadedFile("proof-copy.pdf", b"%PDF-1.4\none")]},
        format="multipart",
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["evidence_count"] == 1

    more = [
        SimpleUploadedFile("proof-two.pdf", b"%PDF-1.4\ntwo"),
        SimpleUploadedFile("proof-three.pdf", b"%PDF-1.4\nthree"),
    ]
    uploaded = client.post(
        evidence_url,
        {"files": more},
        format="multipart",
    )
    assert uploaded.status_code == 201
    assert uploaded.json()["evidence_count"] == 3

    overflow = client.post(
        evidence_url,
        {"files": [SimpleUploadedFile("proof-four.pdf", b"%PDF-1.4\nfour")]},
        format="multipart",
    )
    assert overflow.status_code == 400
    assert AuthorityReportEvidence.objects.filter(report_id=report_id).count() == 3

    invalid = client.post(
        evidence_url,
        {"files": [SimpleUploadedFile("malware.pdf", b"not a pdf")]},
        format="multipart",
    )
    assert invalid.status_code == 400
