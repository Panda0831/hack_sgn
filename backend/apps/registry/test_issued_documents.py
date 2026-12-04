import base64
import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import quote

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.db import connections
from django.utils import timezone

from apps.accounts.models import User, UserRole
from apps.core.errors import Conflict
from apps.notifications.event_handlers import consume_domain_event
from apps.notifications.models import Notification, NotificationType
from apps.notifications.services import create_expiry_reminders
from apps.registry import issued_document_pdf
from apps.registry.models import (
    CertificateTemplate,
    Document,
    DocumentType,
    IssuedDocument,
    IssuedDocumentAction,
    IssuedDocumentAudit,
    IssuedDocumentStatus,
    IssuedDocumentType,
    Status,
)
from apps.registry.services import get_compliance_status, issue_issued_document
from apps.registry.tasks import generate_issued_document

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def issued_document_settings(settings):
    private_key = Ed25519PrivateKey.generate()
    seed = private_key.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    settings.CONTROL_QR_KEYS = json.dumps(
        {"test": base64.urlsafe_b64encode(seed).decode().rstrip("=")}
    )
    settings.CONTROL_QR_ACTIVE_KID = "test"
    settings.ISSUED_DOCUMENT_DEMO_MODE = True
    settings.ISSUED_DOCUMENT_RULES = {}
    settings.ISSUED_DOCUMENT_VERIFY_BASE_URL = "https://api.example.test"


def _supporting_document(*, target, target_type, actor, expires_on=None):
    fields = {
        target_type: target,
        "type": (
            DocumentType.DRIVER_LICENSE
            if target_type == "driver"
            else DocumentType.INSURANCE
        ),
        "expires_on": expires_on or timezone.localdate() + timedelta(days=60),
        "file": f"registry/documents/{target_type}-support.pdf",
        "status": Status.ACTIVE,
        "uploaded_by": actor,
    }
    return Document.objects.create(**fields)


def _pdf_text(document):
    return subprocess.run(
        ["pdftotext", "-layout", document.pdf_file.path, "-"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def _decoded_pdf_qr(document, output_prefix):
    subprocess.run(
        [
            "pdftoppm",
            "-f",
            "1",
            "-singlefile",
            "-png",
            "-scale-to",
            "1200",
            document.pdf_file.path,
            str(output_prefix),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return subprocess.run(
        ["zbarimg", "--quiet", "--raw", f"{output_prefix}.png"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def test_driver_certificate_issue_pdf_private_verification_and_revocation(
    client,
    driver_user,
    driver,
    agent_user,
    police_user,
    private_media,
):
    _supporting_document(
        target=driver,
        target_type="driver",
        actor=driver_user,
    )
    client.force_authenticate(agent_user)
    response = client.post(
        "/api/v1/issued-documents/issue/",
        {
            "document_type": IssuedDocumentType.CAPACITY_CERTIFICATE,
            "driver_id": str(driver.pk),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="driver-certificate-001",
    )
    assert response.status_code == 202
    body = response.json()
    assert body["status"] == IssuedDocumentStatus.PENDING_GENERATION
    assert body["template_version"] == "demo-v1"
    assert body["is_demo"] is True
    assert body["is_valid"] is False
    assert body["download_available"] is False
    assert "verification_token" not in body

    document = IssuedDocument.objects.get(pk=body["id"])
    assert document.beneficiary == driver_user
    assert document.approved_by == agent_user
    assert document.snapshot["driver_name"] == "Chauffeur"
    assert IssuedDocumentAudit.objects.get(
        issued_document=document
    ).action == IssuedDocumentAction.APPROVED

    replay = client.post(
        "/api/v1/issued-documents/issue/",
        {
            "document_type": IssuedDocumentType.CAPACITY_CERTIFICATE,
            "driver_id": str(driver.pk),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="driver-certificate-001",
    )
    assert replay.status_code == 200
    assert replay.json()["id"] == body["id"]

    assert generate_issued_document.apply(
        args=(str(document.pk),), throw=True
    ).get() == "issued"
    document.refresh_from_db()
    with document.pdf_file.open("rb") as stream:
        pdf = stream.read()
    assert pdf.startswith(b"%PDF-")
    assert document.checksum_sha256 == hashlib.sha256(pdf).hexdigest()
    assert document.pdf_file.path.startswith(str(private_media))
    extracted_text = _pdf_text(document)
    assert "SPÉCIMEN — NON OFFICIEL" in extracted_text
    assert document.reference_number in extracted_text
    decoded_qr = _decoded_pdf_qr(
        document, private_media / "issued-document-preview"
    )
    expected_qr = issued_document_pdf._verification_url(document)
    assert hashlib.sha256(decoded_qr.encode()).digest() == hashlib.sha256(
        expected_qr.encode()
    ).digest()
    with pytest.raises(ValueError):
        document.pdf_file.storage.url(document.pdf_file.name)

    client.force_authenticate(driver_user)
    detail = client.get(f"/api/v1/issued-documents/{document.pk}/")
    assert detail.status_code == 200
    assert detail.json()["download_available"] is True
    download = client.get(
        f"/api/v1/issued-documents/{document.pk}/download/"
    )
    assert download.status_code == 200
    assert download["Content-Type"] == "application/pdf"
    assert download["Cache-Control"] == "no-store"
    assert b"".join(download.streaming_content).startswith(b"%PDF-")

    client.force_authenticate(police_user)
    verify_url = (
        "/api/v1/issued-documents/verify/"
        f"{quote(document.verification_token, safe='')}/"
    )
    verification = client.get(verify_url)
    assert verification.status_code == 200
    assert verification["Referrer-Policy"] == "no-referrer"
    assert verification.json()["valid"] is False
    assert verification.json()["is_demo"] is True
    assert client.get(f"/api/v1/issued-documents/{document.pk}/").status_code == 403
    assert client.get(verify_url[:-2] + "x/").status_code == 404

    client.force_authenticate(agent_user)
    revoked = client.post(
        f"/api/v1/issued-documents/{document.pk}/revoke/",
        {"reason": "Dossier à corriger"},
        format="json",
    )
    assert revoked.status_code == 200
    assert revoked.json()["status"] == IssuedDocumentStatus.REVOKED
    assert client.post(
        f"/api/v1/issued-documents/{document.pk}/revoke/",
        {"reason": "Autre motif"},
        format="json",
    ).json()["status"] == IssuedDocumentStatus.REVOKED

    client.force_authenticate(police_user)
    assert client.get(verify_url).json()["status"] == IssuedDocumentStatus.REVOKED
    assert client.get(verify_url).json()["valid"] is False


def test_admin_can_issue_list_download_and_revoke_official_document(
    client, admin_user, driver_user, driver, private_media
):
    _supporting_document(target=driver, target_type="driver", actor=driver_user)
    client.force_authenticate(admin_user)
    issued = client.post(
        "/api/v1/issued-documents/issue/",
        {
            "document_type": IssuedDocumentType.CAPACITY_CERTIFICATE,
            "driver_id": str(driver.pk),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="admin-driver-certificate-001",
    )
    assert issued.status_code == 202
    document = IssuedDocument.objects.get(pk=issued.json()["id"])

    assert generate_issued_document.apply(args=(str(document.pk),), throw=True).get() == "issued"
    listing = client.get("/api/v1/issued-documents/")
    assert listing.status_code == 200
    assert listing.json()["count"] == 1
    download = client.get(f"/api/v1/issued-documents/{document.pk}/download/")
    assert download.status_code == 200
    assert b"".join(download.streaming_content).startswith(b"%PDF-")
    revoked = client.post(
        f"/api/v1/issued-documents/{document.pk}/revoke/",
        {"reason": "Décision administrative"},
        format="json",
    )
    assert revoked.status_code == 200
    assert revoked.json()["status"] == IssuedDocumentStatus.REVOKED


def test_vehicle_authorization_does_not_require_the_authorization_as_evidence(
    client, owner_user, owner, vehicle, agent_user, private_media
):
    _supporting_document(
        target=vehicle,
        target_type="vehicle",
        actor=owner_user,
    )
    Document.objects.create(
        vehicle=vehicle,
        type=DocumentType.REGISTRATION_CARD,
        expires_on=timezone.localdate() + timedelta(days=60),
        file="registry/documents/vehicle-registration.pdf",
        status=Status.ACTIVE,
        uploaded_by=owner_user,
    )
    client.force_authenticate(agent_user)
    response = client.post(
        "/api/v1/issued-documents/issue/",
        {
            "document_type": IssuedDocumentType.OPERATING_AUTHORIZATION,
            "vehicle_id": str(vehicle.pk),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="vehicle-authorization-001",
    )
    assert response.status_code == 202
    document = IssuedDocument.objects.get(pk=response.json()["id"])
    assert document.beneficiary == owner_user
    assert document.vehicle == vehicle
    assert not Document.objects.filter(
        vehicle=vehicle,
        type=DocumentType.OPERATING_PERMIT,
        status=Status.ACTIVE,
    ).exists()
    generate_issued_document.apply(args=(str(document.pk),), throw=True)
    document.refresh_from_db()
    text = _pdf_text(document)
    assert "SPÉCIMEN — NON OFFICIEL" in text
    assert "Autorisation d’exploitation" in text
    assert vehicle.registration_number in text
    decoded_qr = _decoded_pdf_qr(
        document, private_media / "vehicle-authorization-preview"
    )
    expected_qr = issued_document_pdf._verification_url(document)
    assert hashlib.sha256(decoded_qr.encode()).digest() == hashlib.sha256(
        expected_qr.encode()
    ).digest()

    client.force_authenticate(owner_user)
    assert client.get(f"/api/v1/issued-documents/{document.pk}/").status_code == 200
    assert client.get(
        "/api/v1/issued-documents/?document_type=CAPACITY_CERTIFICATE"
    ).json()["count"] == 0


def test_issue_rejects_incomplete_targets_duplicate_keys_and_untrusted_fields(
    client, driver_user, driver, second_driver, agent_user
):
    _supporting_document(target=driver, target_type="driver", actor=driver_user)
    client.force_authenticate(agent_user)
    url = "/api/v1/issued-documents/issue/"
    payload = {
        "document_type": IssuedDocumentType.CAPACITY_CERTIFICATE,
        "driver_id": str(driver.pk),
    }
    assert client.post(url, payload, format="json").status_code == 400
    assert client.post(
        url,
        {**payload, "approved_by": str(agent_user.pk)},
        format="json",
        HTTP_IDEMPOTENCY_KEY="untrusted-fields",
    ).status_code == 400
    assert client.post(
        url,
        {
            "document_type": IssuedDocumentType.CAPACITY_CERTIFICATE,
            "vehicle_id": str(driver.pk),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="wrong-target",
    ).status_code == 400

    first = client.post(
        url, payload, format="json", HTTP_IDEMPOTENCY_KEY="same-key"
    )
    assert first.status_code == 202
    different_payload = {
        "document_type": IssuedDocumentType.CAPACITY_CERTIFICATE,
        "driver_id": str(second_driver.pk),
    }
    changed = client.post(
        url,
        different_payload,
        format="json",
        HTTP_IDEMPOTENCY_KEY="same-key",
    )
    assert changed.status_code == 409
    assert IssuedDocument.objects.count() == 1


def test_target_scope_expiration_and_integrated_compliance(
    client,
    driver_user,
    driver,
    second_driver_user,
    agent_user,
    owner_user,
    owner,
    vehicle,
):
    _supporting_document(target=driver, target_type="driver", actor=driver_user)
    client.force_authenticate(agent_user)
    created = client.post(
        "/api/v1/issued-documents/issue/",
        {
            "document_type": IssuedDocumentType.CAPACITY_CERTIFICATE,
            "driver_id": str(driver.pk),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="scoped-document",
    )
    document = IssuedDocument.objects.get(pk=created.json()["id"])

    client.force_authenticate(driver_user)
    assert client.get(f"/api/v1/issued-documents/{document.pk}/").status_code == 200
    assert client.get("/api/v1/issued-documents/").json()["count"] == 1
    client.force_authenticate(second_driver_user)
    assert client.get(f"/api/v1/issued-documents/{document.pk}/").status_code == 404
    assert client.get("/api/v1/issued-documents/").json()["count"] == 0
    client.force_authenticate(owner_user)
    assert client.get(f"/api/v1/issued-documents/{document.pk}/").status_code == 404
    client.force_authenticate(agent_user)
    assert client.get("/api/v1/issued-documents/").json()["count"] == 1

    expired = IssuedDocument.objects.create(
        reference_number="M501-EXPIRED-001",
        document_type=IssuedDocumentType.OPERATING_AUTHORIZATION,
        vehicle=vehicle,
        beneficiary=owner_user,
        approved_by=agent_user,
        approved_at=timezone.now() - timedelta(days=31),
        issued_at=timezone.now() - timedelta(days=30),
        expires_at=timezone.now() - timedelta(seconds=1),
        status=IssuedDocumentStatus.ISSUED,
        template_version="approved-v1",
        snapshot={"registration_number": vehicle.registration_number},
        idempotency_key_hash=hashlib.sha256(b"expired-key").hexdigest(),
        payload_hash=hashlib.sha256(b"expired-payload").hexdigest(),
        is_demo=False,
    )
    client.force_authenticate(owner_user)
    expired_response = client.get(
        f"/api/v1/issued-documents/{expired.pk}/"
    ).json()
    assert expired_response["status"] == "EXPIRED"
    assert expired_response["is_valid"] is False
    assert client.get(
        "/api/v1/issued-documents/?status=EXPIRED"
    ).json()["count"] == 1
    assert client.get(
        "/api/v1/issued-documents/?status=ISSUED"
    ).json()["count"] == 0

    assert not Document.objects.filter(vehicle=vehicle).exists()
    assert owner.status == Status.ACTIVE
    assert get_compliance_status(vehicle) is None


def test_official_issued_authorization_is_used_without_changing_legacy_documents(
    agent_user, owner_user, owner, vehicle
):
    assert get_compliance_status(vehicle) is None
    supporting_types = (
        DocumentType.REGISTRATION_CARD,
        DocumentType.PATENTE,
        DocumentType.PURPLE_CARD,
        DocumentType.INSPECTION,
        DocumentType.CONFORMITY,
        DocumentType.INSURANCE,
        DocumentType.PROVISIONAL_LICENSE_1,
        DocumentType.PROVISIONAL_LICENSE_2,
    )
    for document_type in supporting_types:
        Document.objects.create(
            vehicle=vehicle,
            type=document_type,
            expires_on=timezone.localdate() + timedelta(days=30),
            file=f"registry/documents/legacy-{document_type.lower()}.pdf",
            status=Status.ACTIVE,
            uploaded_by=owner_user,
        )
    IssuedDocument.objects.create(
        reference_number="M501-CURRENT-001",
        document_type=IssuedDocumentType.OPERATING_AUTHORIZATION,
        vehicle=vehicle,
        beneficiary=owner_user,
        approved_by=agent_user,
        approved_at=timezone.now() - timedelta(days=1),
        issued_at=timezone.now(),
        expires_at=timezone.now() + timedelta(days=1),
        status=IssuedDocumentStatus.ISSUED,
        template_version="approved-v1",
        snapshot={"registration_number": vehicle.registration_number},
        idempotency_key_hash=hashlib.sha256(b"current-key").hexdigest(),
        payload_hash=hashlib.sha256(b"current-payload").hexdigest(),
        is_demo=False,
    )
    assert get_compliance_status(vehicle) is True
    vehicle.status = Status.SUSPENDED
    assert get_compliance_status(vehicle) is False


def test_missing_supporting_document_and_duplicate_active_target_conflict(
    client, driver_user, driver, agent_user
):
    client.force_authenticate(agent_user)
    url = "/api/v1/issued-documents/issue/"
    payload = {
        "document_type": IssuedDocumentType.CAPACITY_CERTIFICATE,
        "driver_id": str(driver.pk),
    }
    assert client.post(
        url, payload, format="json", HTTP_IDEMPOTENCY_KEY="missing-license"
    ).status_code == 409

    _supporting_document(target=driver, target_type="driver", actor=driver_user)
    assert client.post(
        url, payload, format="json", HTTP_IDEMPOTENCY_KEY="first-active"
    ).status_code == 202
    assert client.post(
        url, payload, format="json", HTTP_IDEMPOTENCY_KEY="second-active"
    ).status_code == 409
    assert IssuedDocument.objects.count() == 1


def test_official_issuance_is_blocked_without_approved_rules_and_templates(
    client, driver_user, driver, agent_user, settings
):
    _supporting_document(target=driver, target_type="driver", actor=driver_user)
    settings.ISSUED_DOCUMENT_DEMO_MODE = False
    settings.ISSUED_DOCUMENT_RULES = {}
    client.force_authenticate(agent_user)
    response = client.post(
        "/api/v1/issued-documents/issue/",
        {
            "document_type": IssuedDocumentType.CAPACITY_CERTIFICATE,
            "driver_id": str(driver.pk),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="official-blocked",
    )
    assert response.status_code == 503
    assert IssuedDocument.objects.count() == 0


def test_approved_template_issues_sequential_official_certificates(
    client,
    driver_user,
    driver,
    second_driver_user,
    second_driver,
    agent_user,
    owner_user,
    vehicle,
    settings,
):
    settings.ISSUED_DOCUMENT_DEMO_MODE = False
    settings.ISSUED_DOCUMENT_RULES = {}
    CertificateTemplate.objects.create(
        document_type=IssuedDocumentType.CAPACITY_CERTIFICATE,
        version="municipal-v1",
        validity_days=365,
        is_approved=True,
        approved_by=agent_user,
        approved_at=timezone.now(),
    )
    CertificateTemplate.objects.create(
        document_type=IssuedDocumentType.OPERATING_AUTHORIZATION,
        version="municipal-v1",
        validity_days=365,
        is_approved=True,
        approved_by=agent_user,
        approved_at=timezone.now(),
    )
    _supporting_document(target=driver, target_type="driver", actor=driver_user)
    _supporting_document(
        target=second_driver,
        target_type="driver",
        actor=second_driver_user,
    )
    _supporting_document(target=vehicle, target_type="vehicle", actor=owner_user)
    Document.objects.create(
        vehicle=vehicle,
        type=DocumentType.REGISTRATION_CARD,
        expires_on=timezone.localdate() + timedelta(days=60),
        file="registry/documents/vehicle-registration.pdf",
        status=Status.ACTIVE,
        uploaded_by=owner_user,
    )
    client.force_authenticate(agent_user)
    payload = {
        "document_type": IssuedDocumentType.CAPACITY_CERTIFICATE,
        "driver_id": str(driver.pk),
    }
    first = client.post(
        "/api/v1/issued-documents/issue/",
        payload,
        format="json",
        HTTP_IDEMPOTENCY_KEY="official-sequence-1",
    )
    second = client.post(
        "/api/v1/issued-documents/issue/",
        {**payload, "driver_id": str(second_driver.pk)},
        format="json",
        HTTP_IDEMPOTENCY_KEY="official-sequence-2",
    )
    assert first.status_code == second.status_code == 202
    first_document = IssuedDocument.objects.get(pk=first.json()["id"])
    second_document = IssuedDocument.objects.get(pk=second.json()["id"])
    year = timezone.localtime().year
    assert first_document.reference_number == f"CC-{year}-000001"
    assert second_document.reference_number == f"CC-{year}-000002"
    assert first_document.is_demo is False
    assert generate_issued_document.apply(
        args=(str(first_document.pk),), throw=True
    ).get() == "issued"
    first_document.refresh_from_db()
    assert first_document.is_valid is True
    assert "SPÉCIMEN — NON OFFICIEL" not in _pdf_text(first_document)
    authorization = client.post(
        "/api/v1/issued-documents/issue/",
        {
            "document_type": IssuedDocumentType.OPERATING_AUTHORIZATION,
            "vehicle_id": str(vehicle.pk),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="official-authorization-1",
    )
    assert authorization.status_code == 202
    assert IssuedDocument.objects.get(
        pk=authorization.json()["id"]
    ).reference_number == f"AE-{year}-000001"


def test_official_document_renewal_is_transactional_and_idempotent(
    client, driver_user, driver, agent_user, settings
):
    settings.ISSUED_DOCUMENT_DEMO_MODE = False
    CertificateTemplate.objects.create(
        document_type=IssuedDocumentType.CAPACITY_CERTIFICATE,
        version="municipal-v1",
        validity_days=365,
        is_approved=True,
        approved_by=agent_user,
        approved_at=timezone.now(),
    )
    _supporting_document(target=driver, target_type="driver", actor=driver_user)
    client.force_authenticate(agent_user)
    issued = client.post(
        "/api/v1/issued-documents/issue/",
        {
            "document_type": IssuedDocumentType.CAPACITY_CERTIFICATE,
            "driver_id": str(driver.pk),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="renewal-source",
    )
    original = IssuedDocument.objects.get(pk=issued.json()["id"])
    generate_issued_document.apply(args=(str(original.pk),), throw=True)

    renewal_url = f"/api/v1/issued-documents/{original.pk}/renew/"
    renewed = client.post(
        renewal_url,
        {},
        format="json",
        HTTP_IDEMPOTENCY_KEY="renewal-target",
    )
    assert renewed.status_code == 202
    replacement = IssuedDocument.objects.get(pk=renewed.json()["id"])
    original.refresh_from_db()
    assert original.status == IssuedDocumentStatus.REVOKED
    assert replacement.renewed_from == original
    assert replacement.reference_number == f"CC-{timezone.localtime().year}-000002"

    replay = client.post(
        renewal_url,
        {},
        format="json",
        HTTP_IDEMPOTENCY_KEY="renewal-target",
    )
    assert replay.status_code == 200
    assert replay.json()["id"] == str(replacement.pk)
    assert client.post(
        renewal_url,
        {},
        format="json",
        HTTP_IDEMPOTENCY_KEY="different-renewal-key",
    ).status_code == 409
    assert generate_issued_document.apply(
        args=(str(replacement.pk),), throw=True
    ).get() == "issued"
    replacement.refresh_from_db()
    assert replacement.is_valid is True


@pytest.mark.parametrize(
    "role",
    (
        UserRole.OWNER,
        UserRole.DRIVER,
        UserRole.POLICE,
        UserRole.DECISION_MAKER,
    ),
)
def test_non_municipal_roles_cannot_issue(client, role, driver, driver_user):
    _supporting_document(target=driver, target_type="driver", actor=driver_user)
    actor = User.objects.create_user(
        username=f"issued-{role.lower()}",
        email=f"issued-{role.lower()}@example.test",
        password="Issued-test 2026!",
        role=role,
    )
    client.force_authenticate(actor)
    response = client.post(
        "/api/v1/issued-documents/issue/",
        {
            "document_type": IssuedDocumentType.CAPACITY_CERTIFICATE,
            "driver_id": str(driver.pk),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY=f"denied-{role}",
    )
    assert response.status_code == 403
    assert IssuedDocument.objects.count() == 0


def test_failed_generation_can_be_retried_with_same_idempotency_key(
    client, agent_user, driver_user, driver
):
    _supporting_document(target=driver, target_type="driver", actor=driver_user)
    client.force_authenticate(agent_user)
    payload = {
        "document_type": IssuedDocumentType.CAPACITY_CERTIFICATE,
        "driver_id": str(driver.pk),
    }
    first = client.post(
        "/api/v1/issued-documents/issue/",
        payload,
        format="json",
        HTTP_IDEMPOTENCY_KEY="retry-document",
    )
    document = IssuedDocument.objects.get(pk=first.json()["id"])
    document.status = IssuedDocumentStatus.GENERATION_FAILED
    document.generation_attempts = 4
    document.generation_error_code = "PDF_GENERATION_FAILED"
    document.save(
        update_fields=("status", "generation_attempts", "generation_error_code")
    )

    replay = client.post(
        "/api/v1/issued-documents/issue/",
        payload,
        format="json",
        HTTP_IDEMPOTENCY_KEY="retry-document",
    )
    assert replay.status_code == 200
    document.refresh_from_db()
    assert document.status == IssuedDocumentStatus.PENDING_GENERATION
    assert document.generation_attempts == 0
    assert IssuedDocumentAudit.objects.filter(
        issued_document=document,
        action=IssuedDocumentAction.RETRY,
    ).count() == 1


def test_issued_document_events_are_verified_and_deduplicated(
    client, agent_user, driver_user, driver
):
    _supporting_document(target=driver, target_type="driver", actor=driver_user)
    client.force_authenticate(agent_user)
    response = client.post(
        "/api/v1/issued-documents/issue/",
        {
            "document_type": IssuedDocumentType.CAPACITY_CERTIFICATE,
            "driver_id": str(driver.pk),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="notification-document",
    )
    document = IssuedDocument.objects.get(pk=response.json()["id"])
    generate_issued_document.apply(args=(str(document.pk),), throw=True)
    event = {
        "event_id": "ec26c7dd-b890-4927-b195-07d613dcb089",
        "event_type": "issued_document.ready",
        "payload": {
            "issued_document_id": str(document.pk),
            "recipient_id": str(driver_user.pk),
        },
    }
    assert consume_domain_event(event) == 1
    assert consume_domain_event(event) == 0
    notification = Notification.objects.get(reference_id=document.pk)
    assert notification.recipient == driver_user
    assert notification.type == NotificationType.ISSUED_DOCUMENT_READY
    assert document.verification_token not in notification.message

    event["payload"]["recipient_id"] = str(agent_user.pk)
    with pytest.raises(ValueError):
        consume_domain_event(event)

    document.status = IssuedDocumentStatus.GENERATION_FAILED
    document.save(update_fields=("status",))
    failure_event = {
        "event_id": "a49683fb-d129-4a77-8da2-43fa8ac6a201",
        "event_type": "issued_document.generation_failed",
        "payload": {
            "issued_document_id": str(document.pk),
            "recipient_id": str(agent_user.pk),
        },
    }
    assert consume_domain_event(failure_event) == 1
    failure_notification = Notification.objects.get(
        reference_id=document.pk,
        type=NotificationType.ISSUED_DOCUMENT_GENERATION_FAILED,
    )
    assert failure_notification.recipient == agent_user


def test_official_expiry_reminder_is_scheduled_once_and_demo_is_excluded(
    agent_user, driver_user, driver
):
    expires_at = timezone.now() + timedelta(days=30)
    document = IssuedDocument.objects.create(
        reference_number="M501-REMINDER-001",
        document_type=IssuedDocumentType.CAPACITY_CERTIFICATE,
        driver=driver,
        beneficiary=driver_user,
        approved_by=agent_user,
        approved_at=timezone.now() - timedelta(days=1),
        issued_at=timezone.now(),
        expires_at=expires_at,
        status=IssuedDocumentStatus.ISSUED,
        template_version="approved-v1",
        snapshot={"driver_name": "Chauffeur"},
        idempotency_key_hash=hashlib.sha256(b"reminder-key").hexdigest(),
        payload_hash=hashlib.sha256(b"reminder-payload").hexdigest(),
        is_demo=False,
    )
    today = timezone.localtime(expires_at).date() - timedelta(days=30)
    assert create_expiry_reminders(today=today) == 1
    assert create_expiry_reminders(today=today) == 0
    notification = Notification.objects.get(reference_id=document.pk)
    assert notification.recipient == driver_user
    assert notification.type == NotificationType.DOCUMENT_EXPIRING


def test_renderer_escapes_snapshot_and_blocks_external_resources(
    driver_user, driver, agent_user, monkeypatch, settings
):
    _supporting_document(target=driver, target_type="driver", actor=driver_user)
    document, _ = issue_issued_document(
        actor=agent_user,
        document_type=IssuedDocumentType.CAPACITY_CERTIFICATE,
        driver_id=driver.pk,
        idempotency_key="html-escape",
    )
    settings.ISSUED_DOCUMENT_VERIFY_BASE_URL = ""
    with pytest.raises(issued_document_pdf.DocumentGenerationError):
        issued_document_pdf._verification_url(document)
    settings.ISSUED_DOCUMENT_VERIFY_BASE_URL = "https://api.example.test"
    document.snapshot = {
        "document_title": "Certificat",
        "driver_name": "<script>alert(1)</script>",
    }
    captured = {}

    class CapturedHTML:
        def __init__(self, *, string, url_fetcher):
            captured["html"] = string
            captured["url_fetcher"] = url_fetcher

        def write_pdf(self):
            return b"%PDF-demo"

    monkeypatch.setattr(issued_document_pdf, "HTML", CapturedHTML)
    pdf = issued_document_pdf.render_issued_document_pdf(
        document, issued_at=timezone.now()
    )
    assert pdf.startswith(b"%PDF-")
    assert "<script>" not in captured["html"]
    assert "&lt;script&gt;" in captured["html"]
    with pytest.raises(issued_document_pdf.URLFetchingError):
        captured["url_fetcher"]("https://example.test/secret")


@pytest.mark.django_db(transaction=True)
def test_concurrent_official_issuance_allocates_unique_annual_numbers(
    agent_user,
    driver_user,
    driver,
    second_driver_user,
    second_driver,
    monkeypatch,
    settings,
):
    settings.ISSUED_DOCUMENT_DEMO_MODE = False
    CertificateTemplate.objects.create(
        document_type=IssuedDocumentType.CAPACITY_CERTIFICATE,
        version="municipal-v1",
        validity_days=365,
        is_approved=True,
        approved_by=agent_user,
        approved_at=timezone.now(),
    )
    _supporting_document(target=driver, target_type="driver", actor=driver_user)
    _supporting_document(
        target=second_driver,
        target_type="driver",
        actor=second_driver_user,
    )
    if connections["default"].vendor == "postgresql":
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT inet_server_addr()")
            database_host = cursor.fetchone()[0]
        if database_host:
            monkeypatch.setitem(
                connections.databases["default"], "HOST", str(database_host)
            )

    def issue_for(driver_record, key):
        try:
            return issue_issued_document(
                actor=agent_user,
                document_type=IssuedDocumentType.CAPACITY_CERTIFICATE,
                driver_id=driver_record.pk,
                idempotency_key=key,
            )
        finally:
            connections.close_all()

    with patch("apps.registry.services.enqueue_issued_document_generation"):
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(
                executor.map(
                    lambda pair: issue_for(*pair),
                    ((driver, "sequence-race-a"), (second_driver, "sequence-race-b")),
                )
            )
    references = sorted(document.reference_number for document, _ in results)
    year = timezone.localtime().year
    assert references == [f"CC-{year}-000001", f"CC-{year}-000002"]


@pytest.mark.django_db(transaction=True)
def test_concurrent_issue_for_same_target_creates_only_one_document(
    agent_user, driver_user, driver, monkeypatch
):
    _supporting_document(target=driver, target_type="driver", actor=driver_user)
    if connections["default"].vendor == "postgresql":
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT inet_server_addr()")
            database_host = cursor.fetchone()[0]
        if database_host:
            monkeypatch.setitem(
                connections.databases["default"], "HOST", str(database_host)
            )

    def issue_with_key(key):
        try:
            document, created = issue_issued_document(
                actor=agent_user,
                document_type=IssuedDocumentType.CAPACITY_CERTIFICATE,
                driver_id=driver.pk,
                idempotency_key=key,
            )
            return document.pk, created
        except Conflict:
            return None, False
        finally:
            connections.close_all()

    with patch("apps.registry.services.enqueue_issued_document_generation"):
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(issue_with_key, ("race-a", "race-b")))
    assert sum(created for _, created in results) == 1
    assert IssuedDocument.objects.filter(
        driver=driver,
        status__in=(
            IssuedDocumentStatus.PENDING_GENERATION,
            IssuedDocumentStatus.GENERATION_FAILED,
        ),
    ).count() == 1
