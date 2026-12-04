import base64
import json
from datetime import timedelta

import pytest
from django.test import override_settings
from django.utils import timezone

from apps.control.models import QRCode
from apps.control.services import issue_qr_if_missing
from apps.control.signing import verify_token
from apps.registry import services
from apps.registry.conftest import pdf_upload
from apps.registry.models import (
    Assignment,
    Decision,
    Document,
    DocumentType,
    Driver,
    IssuedDocument,
    Owner,
    Status,
    ValidationAudit,
    Vehicle,
    VehicleType,
)

pytestmark = pytest.mark.django_db


def image_upload():
    from django.core.files.uploadedfile import SimpleUploadedFile

    return SimpleUploadedFile(
        "portrait.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 24, content_type="image/png"
    )


def test_municipal_profile_creation_duplicates_and_permissions(client, agent_user, owner_user):
    client.force_authenticate(owner_user)
    self_profile = client.post("/api/v1/owners/", {}, format="json")
    assert self_profile.status_code == 201
    assert self_profile.json()["user_id"] == str(owner_user.pk)
    assert client.post("/api/v1/owners/", {}, format="json").status_code == 409

    client.force_authenticate(agent_user)
    payload = {
        "first_name": "Aina",
        "last_name": "Rabe",
        "cin": "12 345 678 901",
        "address": "Toamasina",
        "phone": "+261 34 00 000 01",
        "photo": image_upload(),
    }
    response = client.post("/api/v1/owners/", payload, format="multipart")
    assert response.status_code == 201
    owner = Owner.objects.get(pk=response.json()["id"])
    assert owner.user_id is None and owner.cin == payload["cin"]
    assert owner.photo.name and response.json()["photo_available"] is True

    duplicate = client.post(
        "/api/v1/drivers/",
        {
            "first_name": "Tovo",
            "last_name": "Rabe",
            "cin": "12345678901",
            "address": "Toamasina",
            "phone": "+261 34 00 000 02",
            "photo": image_upload(),
        },
        format="multipart",
    )
    assert duplicate.status_code == 409
    assert not Driver.objects.exists()


def test_municipal_uploads_have_one_correct_holder(client, agent_user, private_media):
    client.force_authenticate(agent_user)
    owner = Owner.objects.create(cin="OWNER-1")
    driver = Driver.objects.create(cin="DRIVER-1")
    vehicle = Vehicle.objects.create(
        owner=owner, registration_number="TMM-001", type=VehicleType.TUK_TUK
    )
    cases = (
        ({"owner_id": str(owner.pk)}, DocumentType.IDENTITY_CARD, "owner"),
        ({"driver_id": str(driver.pk)}, DocumentType.IDENTITY_CARD, "driver"),
        ({"vehicle_id": str(vehicle.pk)}, DocumentType.REGISTRATION_CARD, "vehicle"),
    )
    created = []
    for target, document_type, expected in cases:
        response = client.post(
            "/api/v1/documents/",
            target
            | {
                "type": document_type,
                "expires_on": "2027-12-31",
                "file": pdf_upload(),
            },
            format="multipart",
        )
        assert response.status_code == 201, response.content
        document = Document.objects.get(pk=response.json()["id"])
        assert getattr(document, expected + "_id") is not None
        assert sum(bool(value) for value in (document.owner_id, document.driver_id, document.vehicle_id)) == 1
        assert document.file.path.startswith(str(private_media))
        created.append(document.pk)
    assert Document.objects.filter(pk__in=created).count() == 3


def test_required_vehicle_and_driver_document_eligibility(owner, driver):
    vehicle = Vehicle.objects.create(
        owner=owner, registration_number="TMM-002", type=VehicleType.TUK_TUK,
        status=Status.ACTIVE,
    )
    assert services.get_compliance_status(vehicle) is None
    required = (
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
    for index, document_type in enumerate(required):
        Document.objects.create(
            vehicle=vehicle,
            type=document_type,
            expires_on=timezone.localdate() + timedelta(days=30),
            file=f"registry/documents/required-{index}.pdf",
            uploaded_by=owner.user,
            status=Status.ACTIVE,
        )
    assert services.get_compliance_status(vehicle) is True
    expired = vehicle.documents.get(type=DocumentType.PATENTE)
    expired.expires_on = timezone.localdate() - timedelta(days=1)
    expired.save(update_fields=["expires_on"])
    assert services.get_compliance_status(vehicle) is False
    expired.expires_on = timezone.localdate() + timedelta(days=30)
    expired.status = Status.REJECTED
    expired.save(update_fields=["expires_on", "status"])
    assert services.get_compliance_status(vehicle) is False

    cyclo = Vehicle.objects.create(
        owner=owner, registration_number="TMM-003", type=VehicleType.CYCLO_POUSSE,
        status=Status.ACTIVE,
    )
    Document.objects.create(
        vehicle=cyclo,
        type=DocumentType.VIGNETTE,
        expires_on=timezone.localdate() + timedelta(days=5),
        file="registry/documents/vignette.pdf",
        uploaded_by=owner.user,
        status=Status.ACTIVE,
    )
    assert services.get_compliance_status(cyclo) is True
    assert services.get_driver_compliance_status(driver) is False
    Document.objects.create(
        driver=driver,
        type=DocumentType.IDENTITY_CARD,
        expires_on=timezone.localdate() + timedelta(days=5),
        file="registry/documents/identity.pdf",
        uploaded_by=driver.user,
        status=Status.ACTIVE,
    )
    assert services.get_driver_compliance_status(driver) is True
    assert services.get_driver_compliance_status(driver, for_vehicle_type=VehicleType.TUK_TUK) is False
    Document.objects.create(
        driver=driver,
        type=DocumentType.CAPACITY_CERTIFICATE,
        expires_on=timezone.localdate() + timedelta(days=5),
        file="registry/documents/capacity.pdf",
        uploaded_by=driver.user,
        status=Status.ACTIVE,
    )
    assert services.get_driver_compliance_status(driver, for_vehicle_type=VehicleType.TUK_TUK) is True


def test_approval_issues_one_opaque_qr_and_keeps_uploaded_certificates(agent_user):
    seed = base64.urlsafe_b64encode(bytes(range(32))).decode().rstrip("=")
    with override_settings(
        CONTROL_QR_KEYS=json.dumps({"test": seed}), CONTROL_QR_ACTIVE_KID="test"
    ):
        driver = Driver.objects.create(
            first_name="Aina", last_name="Rabe", cin="QR-1", status=Status.PENDING
        )
        uploaded = Document.objects.create(
            driver=driver,
            type=DocumentType.CAPACITY_CERTIFICATE,
            expires_on=timezone.localdate() + timedelta(days=100),
            file="registry/documents/uploaded-certificate.pdf",
            uploaded_by=agent_user,
            status=Status.PENDING,
        )
        services.validate_registry_object(
            obj=driver, actor=agent_user, decision=Decision.APPROVE
        )
        uploaded.refresh_from_db()
        assert uploaded.status == Status.PENDING
        assert uploaded.file.name == "registry/documents/uploaded-certificate.pdf"
        assert not IssuedDocument.objects.exists()

        qr = QRCode.objects.get(driver=driver, revoked_at__isnull=True)
        payload = verify_token(qr.token)
        assert payload["sub"] == str(driver.pk)
        assert not {"first_name", "last_name", "cin", "phone", "address"} & payload.keys()
        same = issue_qr_if_missing(
            actor=agent_user, subject_type="DRIVER", subject_id=driver.pk
        )
        assert same.pk == qr.pk and QRCode.objects.filter(driver=driver).count() == 1
        assert ValidationAudit.objects.filter(
            entity_id=driver.pk, decision=Decision.APPROVE
        ).exists()


def test_assignment_management_is_owner_scoped_and_municipal(client, owner_user, owner, agent_user, driver, vehicle):
    client.force_authenticate(owner_user)
    payload = {
        "vehicle_id": str(vehicle.pk),
        "driver_id": str(driver.pk),
        "starts_at": timezone.now().isoformat(),
    }
    owner_created = client.post("/api/v1/assignments/", payload, format="json")
    assert owner_created.status_code == 201

    client.force_authenticate(agent_user)
    municipal_payload = {
        **payload,
        "starts_at": (timezone.now() + timedelta(minutes=1)).isoformat(),
    }
    response = client.post("/api/v1/assignments/", municipal_payload, format="json")
    assert response.status_code == 201
    assignment = Assignment.objects.get(pk=response.json()["id"])
    updated = client.patch(
        f"/api/v1/assignments/{assignment.pk}/",
        {"ends_at": (timezone.now() + timedelta(hours=1)).isoformat()},
        format="json",
    )
    assert updated.status_code == 200
