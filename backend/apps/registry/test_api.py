from datetime import date, timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User, UserRole
from apps.registry import services
from apps.registry.conftest import PASSWORD, make_user, pdf_upload
from apps.registry.events import assignment_created, vehicle_validated
from apps.registry.models import (
    Assignment,
    Document,
    DocumentType,
    Driver,
    Owner,
    Status,
    ValidationAudit,
    Vehicle,
    VehicleType,
)

pytestmark = pytest.mark.django_db


def _make_compliant_tuk_tuk(vehicle, driver, uploaded_by):
    expires_on = timezone.localdate() + timedelta(days=30)
    vehicle_types = (
        DocumentType.REGISTRATION_CARD,
        DocumentType.PATENTE,
        DocumentType.PURPLE_CARD,
        DocumentType.INSPECTION,
        DocumentType.CONFORMITY,
        DocumentType.INSURANCE,
        DocumentType.PROVISIONAL_LICENSE_1,
        DocumentType.PROVISIONAL_LICENSE_2,
        DocumentType.OPERATING_AUTHORIZATION,
    )
    for document_type in vehicle_types:
        Document.objects.create(
            vehicle=vehicle,
            type=document_type,
            expires_on=expires_on,
            file=f"registry/documents/test-{document_type.lower()}.pdf",
            status=Status.ACTIVE,
            uploaded_by=uploaded_by,
        )
    for document_type in (DocumentType.IDENTITY_CARD, DocumentType.CAPACITY_CERTIFICATE):
        Document.objects.create(
            driver=driver,
            type=document_type,
            expires_on=expires_on,
            file=f"registry/documents/test-driver-{document_type.lower()}.pdf",
            status=Status.ACTIVE,
            uploaded_by=uploaded_by,
        )


def test_owner_profile_creation_and_duplicate(client, owner_user, driver_user):
    client.force_authenticate(owner_user)
    response = client.post("/api/v1/owners/", {}, format="json")
    assert response.status_code == 201
    assert set(response.json()) == {
        "id", "user_id", "status", "first_name", "last_name", "phone",
        "cin", "address", "photo_available",
    }
    assert response.json()["user_id"] == str(owner_user.pk)
    assert response.json()["status"] == Status.PENDING
    assert client.post("/api/v1/owners/", {}, format="json").status_code == 409

    client.force_authenticate(driver_user)
    assert client.post("/api/v1/owners/", {}, format="json").status_code == 403

    anonymous = APIClient()
    assert anonymous.post("/api/v1/owners/", {}, format="json").status_code == 401


def test_driver_profile_creation_and_duplicate(client, driver_user, owner_user):
    client.force_authenticate(driver_user)
    response = client.post("/api/v1/drivers/", {}, format="json")
    assert response.status_code == 201
    assert set(response.json()) == {
        "id", "user_id", "status", "first_name", "last_name", "phone",
        "cin", "address", "photo_available", "is_compliant", "compliance_reasons",
    }
    assert response.json()["status"] == Status.PENDING
    assert client.post("/api/v1/drivers/", {}, format="json").status_code == 409

    client.force_authenticate(owner_user)
    assert client.post("/api/v1/drivers/", {}, format="json").status_code == 403


def test_profile_patch_is_empty_and_scoped(client, owner_user, other_owner, agent_user):
    owner = Owner.objects.create(user=owner_user, status=Status.ACTIVE)
    client.force_authenticate(owner_user)
    assert client.patch(f"/api/v1/owners/{owner.pk}/", {}, format="json").status_code == 200
    assert (
        client.patch(
            f"/api/v1/owners/{owner.pk}/", {"status": "ACTIVE"}, format="json"
        ).status_code
        == 400
    )
    assert client.patch(f"/api/v1/owners/{other_owner.pk}/", {}, format="json").status_code == 404

    client.force_authenticate(agent_user)
    assert client.patch(f"/api/v1/owners/{owner.pk}/", {"first_name": "Agent"}, format="json").status_code == 200


def test_vehicle_creation_validation_and_visibility(
    client, owner_user, owner, other_owner, agent_user, police_user, driver
):
    client.force_authenticate(owner_user)
    response = client.post(
        "/api/v1/vehicles/",
        {
            "registration_number": "TM-501-0001",
            "type": "TUK_TUK",
            "declared_zone": "Analakely",
        },
        format="json",
    )
    assert response.status_code == 201
    assert set(response.json()) == {
        "id",
        "registration_number",
        "type",
        "owner_id",
        "declared_zone",
        "status",
        "is_compliant",
        "compliance_reasons",
        "photo_available",
    }
    assert response.json()["status"] == Status.PENDING
    assert response.json()["is_compliant"] is None
    vehicle_id = response.json()["id"]

    assert (
        client.post(
            "/api/v1/vehicles/",
            {"registration_number": "tm-501-0001", "type": "TUK_TUK"},
            format="json",
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/vehicles/",
            {"registration_number": "TM 501 0001", "type": "TUK_TUK"},
            format="json",
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/vehicles/",
            {"registration_number": "TM-501-0002", "type": "UNKNOWN"},
            format="json",
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/vehicles/",
            {"registration_number": "TM-501-0003", "type": "TUK_TUK", "status": "ACTIVE"},
            format="json",
        ).status_code
        == 400
    )
    assert Vehicle.objects.filter(owner=owner).count() == 1

    other_vehicle = Vehicle.objects.create(
        owner=other_owner, registration_number="TM-501-0009", type=VehicleType.TUK_TUK
    )
    assert client.get(f"/api/v1/vehicles/{other_vehicle.pk}/").status_code == 404

    client.force_authenticate(agent_user)
    assert client.get(f"/api/v1/vehicles/{vehicle_id}/").status_code == 200

    client.force_authenticate(police_user)
    assert client.get("/api/v1/vehicles/").status_code == 403

    client.force_authenticate(owner_user)
    assert (
        client.patch(
            f"/api/v1/vehicles/{vehicle_id}/",
            {"declared_zone": "Isotry"},
            format="json",
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/vehicles/{vehicle_id}/", {"status": "ACTIVE"}, format="json"
        ).status_code
        == 400
    )
    assert (
        client.patch(
            f"/api/v1/vehicles/{vehicle_id}/", {"type": "CYCLO_POUSSE"}, format="json"
        ).status_code
        == 400
    )


def test_validation_flow_audit_and_events(
    client, owner_user, agent_user, vehicle, django_capture_on_commit_callbacks
):
    payloads = []
    vehicle_validated.connect(
        lambda **kwargs: payloads.append(kwargs), weak=False
    )

    vehicle.status = Status.PENDING
    vehicle.save(update_fields=["status"])

    client.force_authenticate(owner_user)
    assert (
        client.post(
            f"/api/v1/vehicles/{vehicle.pk}/validate/",
            {"decision": "APPROVE"},
            format="json",
        ).status_code
        == 403
    )

    client.force_authenticate(agent_user)
    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(
            f"/api/v1/vehicles/{vehicle.pk}/validate/",
            {"decision": "APPROVE"},
            format="json",
        )
    assert response.status_code == 200 and response.json()["status"] == Status.ACTIVE
    assert ValidationAudit.objects.filter(entity_id=vehicle.pk).count() == 1
    assert payloads and payloads[0]["entity_type"] == "VEHICLE"
    assert payloads[0]["status"] == Status.ACTIVE

    assert (
        client.post(
            f"/api/v1/vehicles/{vehicle.pk}/validate/",
            {"decision": "APPROVE"},
            format="json",
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/vehicles/{vehicle.pk}/validate/",
            {"decision": "REJECT"},
            format="json",
        ).status_code
        == 400
    )

    pending = Vehicle.objects.create(
        owner=vehicle.owner, registration_number="TM-501-0002", type=VehicleType.TUK_TUK
    )
    rejected = client.post(
        f"/api/v1/vehicles/{pending.pk}/validate/",
        {"decision": "REJECT", "reason": "Dossier incomplet"},
        format="json",
    )
    assert rejected.status_code == 200 and rejected.json()["status"] == Status.REJECTED
    audit = ValidationAudit.objects.get(entity_id=pending.pk)
    assert audit.reason == "Dossier incomplet" and audit.actor == agent_user


def test_document_upload_private_storage_and_xor(
    client, owner_user, owner, driver_user, driver, agent_user, vehicle, private_media
):
    client.force_authenticate(agent_user)
    response = client.post(
        "/api/v1/documents/",
        {
            "vehicle_id": str(vehicle.pk),
            "type": "OPERATING_PERMIT",
            "expires_on": "2027-01-01",
            "file": pdf_upload(),
        },
        format="multipart",
    )
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {
        "id", "owner_id", "vehicle_id", "driver_id", "type", "expires_on", "status",
    }
    assert body["status"] == Status.PENDING and body["driver_id"] is None

    document = Document.objects.get(pk=body["id"])
    assert document.file.path.startswith(str(private_media))
    assert not document.file.path.startswith(str(private_media / ".." / "media"))
    with pytest.raises(ValueError):
        document.file.storage.url(document.file.name)

    assert (
        client.post(
            "/api/v1/documents/",
            {
                "vehicle_id": str(vehicle.pk),
                "driver_id": str(driver.pk),
                "type": "INSURANCE",
                "expires_on": "2027-01-01",
                "file": pdf_upload(),
            },
            format="multipart",
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/documents/",
            {"type": "INSURANCE", "expires_on": "2027-01-01", "file": pdf_upload()},
            format="multipart",
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/documents/",
            {
                "vehicle_id": str(vehicle.pk),
                "type": "INSURANCE",
                "expires_on": "2027-01-02",
                "file": pdf_upload(content=b"not a pdf"),
            },
            format="multipart",
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/documents/",
            {
                "vehicle_id": str(vehicle.pk),
                "type": "INSURANCE",
                "expires_on": "2027-01-03",
                "file": pdf_upload(
                    name="big.pdf", content=b"%PDF-" + b"0" * (5 * 1024 * 1024)
                ),
            },
            format="multipart",
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/documents/",
            {
                "vehicle_id": str(vehicle.pk),
                "type": "OPERATING_PERMIT",
                "expires_on": "2027-01-01",
                "file": pdf_upload(),
            },
            format="multipart",
        ).status_code
        == 409
    )
    assert Document.objects.filter(vehicle=vehicle).count() == 1

    client.force_authenticate(driver_user)
    driver_response = client.post(
        "/api/v1/documents/",
        {
            "driver_id": str(driver.pk),
            "type": "DRIVER_LICENSE",
            "expires_on": "2027-01-01",
            "file": pdf_upload(),
        },
        format="multipart",
    )
    assert driver_response.status_code == 403
    assert (
        client.post(
            "/api/v1/documents/",
            {
                "driver_id": str(driver.pk),
                "type": "DRIVER_LICENSE",
                "expires_on": "2027-01-01",
                "file": pdf_upload(),
            },
            format="multipart",
        ).status_code
        == 403
    )

    client.force_authenticate(owner_user)
    assert (
        client.post(
            "/api/v1/documents/",
            {
                "driver_id": str(driver.pk),
                "type": "OTHER",
                "expires_on": "2027-01-01",
                "file": pdf_upload(),
            },
            format="multipart",
        ).status_code
        == 403
    )

    client.force_authenticate(agent_user)
    agent_response = client.post(
        "/api/v1/documents/",
        {
            "driver_id": str(driver.pk),
            "type": "OTHER",
            "expires_on": "2027-02-01",
            "file": pdf_upload(),
        },
        format="multipart",
    )
    assert agent_response.status_code == 201
    assert agent_response.json()["driver_id"] == str(driver.pk)


def test_compliance_and_expired_document(client, owner_user, agent_user, vehicle):
    client.force_authenticate(agent_user)
    assert client.get(f"/api/v1/vehicles/{vehicle.pk}/").json()["is_compliant"] is None

    today = timezone.now().date()
    for document_type in (
        DocumentType.REGISTRATION_CARD,
        DocumentType.PATENTE,
        DocumentType.PURPLE_CARD,
        DocumentType.INSPECTION,
        DocumentType.CONFORMITY,
        DocumentType.INSURANCE,
        DocumentType.PROVISIONAL_LICENSE_1,
        DocumentType.PROVISIONAL_LICENSE_2,
        DocumentType.OPERATING_PERMIT,
    ):
        Document.objects.create(
            vehicle=vehicle,
            type=document_type,
            expires_on=today + timedelta(days=30),
            file=f"registry/documents/{document_type.lower()}.pdf",
            status=Status.ACTIVE,
            uploaded_by=owner_user,
        )
    assert services.get_compliance_status(vehicle) is True

    Document.objects.filter(vehicle=vehicle).update(expires_on=today - timedelta(days=1))
    vehicle.refresh_from_db()
    assert services.get_compliance_status(vehicle) is False

    Document.objects.filter(vehicle=vehicle).delete()
    Document.objects.create(
        vehicle=vehicle,
        type=DocumentType.OPERATING_PERMIT,
        expires_on=today + timedelta(days=30),
        file="registry/documents/demo.pdf",
        status=Status.PENDING,
        uploaded_by=owner_user,
    )
    assert services.get_compliance_status(vehicle) is False

    Document.objects.filter(vehicle=vehicle).update(status=Status.ACTIVE)
    vehicle.status = Status.PENDING
    vehicle.save(update_fields=["status"])
    assert services.get_compliance_status(vehicle) is False


def test_expired_document_cannot_be_approved(client, owner_user, agent_user, vehicle):
    today = timezone.now().date()
    document = Document.objects.create(
        vehicle=vehicle,
        type=DocumentType.OPERATING_PERMIT,
        expires_on=today - timedelta(days=1),
        file="registry/documents/demo.pdf",
        status=Status.PENDING,
        uploaded_by=owner_user,
    )
    client.force_authenticate(agent_user)
    response = client.post(
        f"/api/v1/documents/{document.pk}/validate/",
        {"decision": "APPROVE"},
        format="json",
    )
    assert response.status_code == 409
    document.refresh_from_db()
    assert document.status == Status.PENDING
    assert not ValidationAudit.objects.filter(entity_id=document.pk).exists()


def test_validated_document_cannot_be_modified(client, owner_user, agent_user, vehicle):
    document = Document.objects.create(
        vehicle=vehicle,
        type=DocumentType.OPERATING_PERMIT,
        expires_on=timezone.now().date() + timedelta(days=30),
        file="registry/documents/demo.pdf",
        status=Status.ACTIVE,
        uploaded_by=owner_user,
    )
    client.force_authenticate(agent_user)
    response = client.patch(
        f"/api/v1/documents/{document.pk}/",
        {"expires_on": "2028-01-01"},
        format="json",
    )
    assert response.status_code == 409
    document.refresh_from_db()
    assert document.expires_on != date(2028, 1, 1)


def test_two_drivers_one_vehicle_and_one_driver_two_vehicles(
    client, owner_user, owner, driver_user, driver, second_driver, vehicle, agent_user
):
    second_vehicle = Vehicle.objects.create(
        owner=owner, registration_number="TM-501-0002", type=VehicleType.CYCLO_POUSSE,
        status=Status.ACTIVE,
    )
    client.force_authenticate(agent_user)
    starts = (timezone.now() - timedelta(days=1)).isoformat()
    for driver_id, vehicle_id, ends in [
        (driver.pk, vehicle.pk, (timezone.now() + timedelta(hours=1)).isoformat()),
        (second_driver.pk, vehicle.pk, (timezone.now() + timedelta(hours=2)).isoformat()),
        (driver.pk, second_vehicle.pk, None),
    ]:
        response = client.post(
            "/api/v1/assignments/",
            {
                "vehicle_id": str(vehicle_id),
                "driver_id": str(driver_id),
                "starts_at": starts,
                "ends_at": ends,
            },
            format="json",
        )
        assert response.status_code == 201, response.json()
        assert set(response.json()) == {
            "id",
            "vehicle_id",
            "driver_id",
            "starts_at",
            "ends_at",
        }

    assert client.get("/api/v1/assignments/").json()["count"] == 3

    client.force_authenticate(driver_user)
    assert client.get("/api/v1/assignments/").json()["count"] == 2
    assert client.get(f"/api/v1/vehicles/{second_vehicle.pk}/").status_code == 200

    pending_driver = Driver.objects.create(
        user=make_user("pending-driver@example.test", UserRole.DRIVER)
    )
    client.force_authenticate(agent_user)
    assert (
        client.post(
            "/api/v1/assignments/",
            {
                "vehicle_id": str(vehicle.pk),
                "driver_id": str(pending_driver.pk),
                "starts_at": starts,
            },
            format="json",
        ).status_code
        == 409
    )

    client.force_authenticate(driver_user)
    assert (
        client.post(
            "/api/v1/assignments/",
            {
                "vehicle_id": str(vehicle.pk),
                "driver_id": str(driver.pk),
                "starts_at": starts,
            },
            format="json",
        ).status_code
        == 403
    )
    own = Assignment.objects.get(driver=driver, ends_at__isnull=True)
    closed = client.patch(
        f"/api/v1/assignments/{own.pk}/",
        {"ends_at": (timezone.now() - timedelta(minutes=1)).isoformat()},
        format="json",
    )
    assert closed.status_code == 403
    assert (
        client.patch(
            f"/api/v1/assignments/{own.pk}/",
            {"starts_at": "2026-12-03T06:00:00Z"},
            format="json",
        ).status_code
        == 403
    )


def test_verify_assignment_states(
    client, owner_user, compliant_driver, compliant_vehicle
):
    moment = timezone.now()
    past = Assignment.objects.create(
        vehicle=compliant_vehicle,
        driver=compliant_driver,
        starts_at=moment - timedelta(hours=3),
        ends_at=moment - timedelta(hours=2),
        created_by=owner_user,
    )
    result = services.verify_assignment(
        compliant_vehicle, compliant_driver, at=moment
    )
    assert result["is_valid"] is False
    assert result["reason_codes"] == ["ASSIGNMENT_EXPIRED"]

    past.ends_at = moment + timedelta(hours=2)
    past.save(update_fields=["ends_at"])
    result = services.verify_assignment(
        compliant_vehicle, compliant_driver, at=moment
    )
    assert result["is_valid"] is True and result["assignment_id"] == str(past.pk)

    future = Assignment.objects.create(
        vehicle=compliant_vehicle,
        driver=compliant_driver,
        starts_at=moment + timedelta(hours=3),
        created_by=owner_user,
    )
    result = services.verify_assignment(
        compliant_vehicle,
        compliant_driver,
        at=moment + timedelta(hours=4),
    )
    assert result["is_valid"] is True and result["assignment_id"] == str(future.pk)
    result = services.verify_assignment(
        compliant_vehicle,
        compliant_driver,
        at=moment - timedelta(hours=5),
    )
    assert result["reason_codes"] == ["ASSIGNMENT_NOT_STARTED"]

    compliant_vehicle.status = Status.SUSPENDED
    compliant_vehicle.save(update_fields=["status"])
    result = services.verify_assignment(
        compliant_vehicle, compliant_driver, at=moment
    )
    assert "VEHICLE_INACTIVE" in result["reason_codes"]


def test_assignment_history_filters_active_ended_and_all(
    client, owner_user, owner, driver, vehicle
):
    now = timezone.now()
    active = Assignment.objects.create(
        vehicle=vehicle,
        driver=driver,
        starts_at=now - timedelta(days=1),
        ends_at=None,
        created_by=owner_user,
    )
    ended = Assignment.objects.create(
        vehicle=vehicle,
        driver=driver,
        starts_at=now - timedelta(days=4),
        ends_at=now - timedelta(days=2),
        created_by=owner_user,
    )

    client.force_authenticate(owner_user)
    active_result = client.get("/api/v1/assignments/?status=active")
    ended_result = client.get("/api/v1/assignments/?status=ended")
    all_result = client.get("/api/v1/assignments/?status=all")
    assert active_result.status_code == ended_result.status_code == all_result.status_code == 200
    assert [item["id"] for item in active_result.json()["results"]] == [str(active.pk)]
    assert [item["id"] for item in ended_result.json()["results"]] == [str(ended.pk)]
    assert {item["id"] for item in all_result.json()["results"]} == {
        str(active.pk),
        str(ended.pk),
    }
    assert client.get("/api/v1/assignments/?status=unknown").status_code == 400


def test_duplicate_detection(owner, driver, vehicle, owner_user):
    from django.db import IntegrityError, transaction

    with pytest.raises(IntegrityError), transaction.atomic():
        Vehicle.objects.create(
            owner=owner, registration_number="TM 501 0001", type=VehicleType.TUK_TUK
        )
    today = timezone.now().date()
    for days in (10, 20):
        Document.objects.create(
            vehicle=vehicle,
            type=DocumentType.OPERATING_PERMIT,
            expires_on=today + timedelta(days=days),
            file="registry/documents/demo.pdf",
            status=Status.ACTIVE,
            uploaded_by=owner_user,
        )
    now = timezone.now()
    for hours in (0, 1):
        Assignment.objects.create(
            vehicle=vehicle,
            driver=driver,
            starts_at=now + timedelta(hours=hours),
            ends_at=now + timedelta(hours=5),
            created_by=owner_user,
        )

    duplicates = services.find_duplicate_records()
    assert duplicates["vehicles"] == []
    assert len(duplicates["documents"]) == 1
    assert len(duplicates["assignments"]) == 1
    assert duplicates["owners"] == [] and duplicates["drivers"] == []


def test_third_party_access_returns_404(
    client, owner_user, other_owner, other_owner_user, vehicle, driver_user
):
    client.force_authenticate(other_owner_user)
    assert client.get(f"/api/v1/vehicles/{vehicle.pk}/").status_code == 404
    assert (
        client.patch(
            f"/api/v1/vehicles/{vehicle.pk}/",
            {"declared_zone": "X"},
            format="json",
        ).status_code
        == 404
    )
    assert client.get(f"/api/v1/owners/{owner_user.owner_profile.pk}/").status_code == 404

    client.force_authenticate(driver_user)
    assert client.get(f"/api/v1/vehicles/{vehicle.pk}/").status_code == 404


def test_pagination_methods_and_openapi(client, owner_user, owner):
    for index in range(3):
        Vehicle.objects.create(
            owner=owner,
            registration_number=f"TM-501-100{index}",
            type=VehicleType.TUK_TUK,
        )
    client.force_authenticate(owner_user)
    page = client.get("/api/v1/vehicles/?page_size=2").json()
    assert page["count"] == 3 and len(page["results"]) == 2

    vehicle = Vehicle.objects.first()
    assert client.put(f"/api/v1/vehicles/{vehicle.pk}/", {}, format="json").status_code == 405
    assert client.delete(f"/api/v1/vehicles/{vehicle.pk}/").status_code == 405

    root = User.objects.create_superuser("root", "root@example.test", PASSWORD)
    client.force_authenticate(root)
    schema = client.get("/api/v1/schema/").json()
    registry_paths = {
        path: set(methods)
        for path, methods in schema["paths"].items()
        if path.split("/")[3]
        in {"owners", "drivers", "vehicles", "documents", "assignments"}
        and "/qr/" not in path
    }
    assert {
        "/api/v1/owners/",
        "/api/v1/owners/{id}/",
        "/api/v1/owners/{id}/deactivate/",
        "/api/v1/owners/{id}/history/",
        "/api/v1/owners/{id}/validate/",
        "/api/v1/drivers/",
        "/api/v1/drivers/{id}/",
        "/api/v1/drivers/{id}/deactivate/",
        "/api/v1/drivers/{id}/history/",
        "/api/v1/drivers/{id}/validate/",
        "/api/v1/vehicles/",
        "/api/v1/vehicles/{id}/",
        "/api/v1/vehicles/{id}/deactivate/",
        "/api/v1/vehicles/{id}/history/",
        "/api/v1/vehicles/{id}/validate/",
        "/api/v1/documents/",
        "/api/v1/documents/{id}/",
        "/api/v1/documents/{id}/file/",
        "/api/v1/documents/{id}/validate/",
        "/api/v1/assignments/",
        "/api/v1/assignments/{id}/",
    } <= set(registry_paths)
    assert registry_paths["/api/v1/owners/"] == {"get", "post"}
    assert registry_paths["/api/v1/owners/{id}/"] == {"get", "patch"}
    assert registry_paths["/api/v1/assignments/{id}/"] == {"get", "patch"}


def test_rollback_on_invalid_writes(client, owner_user, owner, vehicle, agent_user):
    client.force_authenticate(agent_user)
    before = Document.objects.count()
    response = client.post(
        "/api/v1/documents/",
        {
            "vehicle_id": str(vehicle.pk),
            "type": "OPERATING_PERMIT",
            "expires_on": "2027-01-01",
            "file": pdf_upload(content=b"invalid"),
        },
        format="multipart",
    )
    assert response.status_code == 400
    assert Document.objects.count() == before

    response = client.post(
        "/api/v1/assignments/",
        {
            "vehicle_id": str(vehicle.pk),
            "driver_id": str(
                Driver.objects.create(
                    user=make_user("driver-x@example.test", UserRole.DRIVER),
                    status=Status.ACTIVE,
                ).pk
            ),
            "starts_at": "2026-12-03T10:00:00Z",
            "ends_at": "2026-12-03T09:00:00Z",
        },
        format="json",
    )
    assert response.status_code == 400
    assert Assignment.objects.count() == 0


def test_assignment_event_and_expiring_documents(
    client, owner_user, owner, driver, vehicle, agent_user, django_capture_on_commit_callbacks
):
    payloads = []
    assignment_created.connect(
        lambda **kwargs: payloads.append(kwargs), weak=False
    )
    client.force_authenticate(agent_user)
    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(
            "/api/v1/assignments/",
            {
                "vehicle_id": str(vehicle.pk),
                "driver_id": str(driver.pk),
                "starts_at": "2026-12-03T07:00:00Z",
            },
            format="json",
        )
    assert response.status_code == 201
    assert payloads and payloads[0]["vehicle_id"] == str(vehicle.pk)

    today = timezone.now().date()
    near = Document.objects.create(
        vehicle=vehicle,
        type=DocumentType.INSURANCE,
        expires_on=today + timedelta(days=5),
        file="registry/documents/near.pdf",
        status=Status.ACTIVE,
        uploaded_by=owner_user,
    )
    Document.objects.create(
        vehicle=vehicle,
        type=DocumentType.INSURANCE,
        expires_on=today + timedelta(days=40),
        file="registry/documents/far.pdf",
        status=Status.ACTIVE,
        uploaded_by=owner_user,
    )
    expiring = list(services.get_expiring_documents(days=30))
    assert [document.pk for document in expiring] == [near.pk]

    snapshot = services.get_vehicle_snapshot(vehicle)
    assert snapshot["is_compliant"] is False
    assert len(snapshot["documents"]) == 2
    driver_snapshot = services.get_driver_snapshot(driver)
    assert driver_snapshot["id"] == str(driver.pk)


def test_anonymous_and_police_access(client, police_user, vehicle):
    assert client.get("/api/v1/vehicles/").status_code == 401
    client.force_authenticate(police_user)
    for path in (
        "/api/v1/owners/",
        "/api/v1/drivers/",
        "/api/v1/vehicles/",
        "/api/v1/documents/",
        "/api/v1/assignments/",
    ):
        assert client.get(path).status_code == 403
