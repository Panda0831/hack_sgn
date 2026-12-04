from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from threading import Barrier
from uuid import uuid4

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connections, transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.core.errors import Conflict
from apps.core.events import domain_event
from apps.registry import services
from apps.registry.conftest import pdf_upload
from apps.registry.models import (
    Assignment,
    Document,
    Driver,
    Status,
    ValidationAudit,
    Vehicle,
)
from apps.registry.storage import private_storage

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("resource", ["owners", "drivers", "vehicles", "documents"])
@pytest.mark.parametrize("method", ["get", "head", "options"])
def test_validation_methods_return_405(client, agent_user, resource, method):
    client.force_authenticate(agent_user)
    response = getattr(client, method)(f"/api/v1/{resource}/{uuid4()}/validate/")
    assert response.status_code == 405


def test_stale_document_preserves_approval(vehicle, owner_user, agent_user):
    doc = Document.objects.create(
        vehicle=vehicle, type="OPERATING_PERMIT",
        expires_on=timezone.now().date() + timedelta(days=10),
        file="test.pdf", uploaded_by=owner_user,
    )
    services.validate_registry_object(obj=Document.objects.get(pk=doc.pk), actor=agent_user, decision="APPROVE")
    with pytest.raises(Conflict):
        services.update_document(actor=owner_user, document=doc, expires_on=timezone.now().date())
    doc.refresh_from_db()
    assert doc.status == Status.ACTIVE
    assert ValidationAudit.objects.filter(entity_id=doc.pk).count() == 1


def test_stale_vehicle_preserves_status(owner, owner_user, agent_user):
    old = Vehicle.objects.create(owner=owner, registration_number="STALE-001", type="TUK_TUK")
    services.validate_registry_object(obj=Vehicle.objects.get(pk=old.pk), actor=agent_user, decision="APPROVE")
    services.update_vehicle(actor=owner_user, vehicle=old, declared_zone="Zone A")
    old.refresh_from_db()
    assert old.status == Status.ACTIVE


def test_service_validation_requires_role(vehicle, owner_user):
    vehicle.status = Status.PENDING
    vehicle.save()
    with pytest.raises(PermissionDenied):
        services.validate_registry_object(obj=vehicle, actor=owner_user, decision="APPROVE")
    assert not ValidationAudit.objects.exists()


def test_driver_can_only_shorten_assignment(client, driver_user, driver, vehicle, owner_user):
    now = timezone.now()
    assignment = Assignment.objects.create(
        vehicle=vehicle, driver=driver, starts_at=now-timedelta(days=3),
        ends_at=now-timedelta(days=1), created_by=owner_user,
    )
    client.force_authenticate(driver_user)
    url = f"/api/v1/assignments/{assignment.pk}/"
    for end in (None, now.isoformat(), (now+timedelta(days=1)).isoformat()):
        assert client.patch(url, {"ends_at": end}, format="json").status_code == 403
    assert client.patch(url, {"ends_at": (now-timedelta(days=2)).isoformat()}, format="json").status_code == 200


@pytest.mark.django_db(transaction=True)
def test_plate_uniqueness_under_concurrency(owner, owner_user, monkeypatch):
    barrier = Barrier(2)
    original = services._ensure_unique_plate

    def checked(value, **kwargs):
        original(value, **kwargs)
        barrier.wait(timeout=10)

    monkeypatch.setattr(services, "_ensure_unique_plate", checked)

    def create(plate):
        try:
            services.create_vehicle(actor=owner_user, registration_number=plate, type="TUK_TUK")
            return 201
        except Conflict:
            return 409
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(create, ("TM-8888", "TM8888"))) == [201, 409]


def test_core_events_commit_rollback_and_failed_receiver(
    vehicle, owner_user, driver, django_capture_on_commit_callbacks
):
    received = []

    def capture(sender, event, **kwargs):
        received.append(event)

    def failing(sender, event, **kwargs):
        raise RuntimeError("test subscriber")

    domain_event.connect(capture)
    domain_event.connect(failing)
    try:
        with django_capture_on_commit_callbacks(execute=True):
            services.create_assignment(
                actor=owner_user, vehicle_id=vehicle.pk,
                driver_id=driver.pk, starts_at=timezone.now(),
            )
            assert received == []
        assert received[0]["event_type"] == "assignment.created"
        assert received[0]["event_id"] and received[0]["occurred_at"]
        with django_capture_on_commit_callbacks(execute=True):
            with pytest.raises(ValueError), transaction.atomic():
                services.create_assignment(
                    actor=owner_user, vehicle_id=vehicle.pk,
                    driver_id=driver.pk, starts_at=timezone.now(),
                )
                raise ValueError()
        assert len(received) == 1
    finally:
        domain_event.disconnect(capture)
        domain_event.disconnect(failing)


def test_admin_decisions_and_private_photo(client, vehicle, owner_user, private_media):
    root = User.objects.create_superuser("root-review", "root-review@example.test", "Review-case 6842!")
    client.force_login(root)
    doc = Document.objects.create(
        vehicle=vehicle, type="OPERATING_PERMIT",
        expires_on=timezone.now().date()-timedelta(days=1), file="test.pdf",
        uploaded_by=owner_user,
    )
    url = f"/admin/registry/document/{doc.pk}/change/"
    response = client.post(url, {"status": "ACTIVE", "_save": "Save"})
    assert response.status_code == 302
    doc.refresh_from_db()
    assert doc.status == Status.PENDING and not ValidationAudit.objects.exists()
    response = client.post(url, {"decision": "APPROVE", "_save": "Save"})
    assert response.status_code == 200
    assert not ValidationAudit.objects.exists()
    response = client.post(url, {"decision": "REJECT", "reason": "Pièce expirée", "_save": "Save"})
    assert response.status_code == 302
    doc.refresh_from_db()
    assert doc.status == Status.REJECTED
    assert ValidationAudit.objects.get().reason == "Pièce expirée"

    vehicle.status = Status.PENDING
    vehicle.save()
    response = client.post(f"/admin/registry/vehicle/{vehicle.pk}/change/", {
        "decision": "APPROVE", "_save": "Save",
        "photo_upload": SimpleUploadedFile("photo.jpg", b"\xff\xd8\xffdemo", content_type="image/jpeg"),
    })
    assert response.status_code == 302
    vehicle.refresh_from_db()
    assert vehicle.status == Status.ACTIVE
    assert vehicle.photo.storage.exists(vehicle.photo.name)
    with pytest.raises(ValueError):
        _ = vehicle.photo.url


@pytest.mark.parametrize("profile_kind", ["owners", "drivers"])
def test_edit_profile(client, owner_user, driver_user, other_owner, profile_kind):
    from apps.registry.models import Owner

    user = owner_user if profile_kind == "owners" else driver_user
    model = Owner if profile_kind == "owners" else Driver
    profile = model.objects.create(user=user)
    client.force_authenticate(user)
    url = f"/api/v1/{profile_kind}/{profile.pk}/"
    fields = {"first_name": "Demo", "last_name": "Fictif", "phone": "+261 34 00 000 00"}
    result = client.patch(url, fields, format="json")
    assert result.status_code == 200
    assert all(result.json()[key] == value for key, value in fields.items())
    assert client.patch(url, {"phone": "invalid"}, format="json").status_code == 400
    assert client.patch(url, {"status": "ACTIVE"}, format="json").status_code == 400
    client.force_authenticate(other_owner.user)
    assert client.patch(url, fields, format="json").status_code in (403, 404)


def test_assignment_id_interface(compliant_vehicle, compliant_driver, owner_user):
    Assignment.objects.create(
        vehicle=compliant_vehicle,
        driver=compliant_driver,
        starts_at=timezone.now()-timedelta(hours=1),
        created_by=owner_user,
    )
    assert services.verify_assignment(
        vehicle_id=compliant_vehicle.pk, driver_id=compliant_driver.pk
    ) == {
        "status": "VALID", "reason_code": "ASSIGNMENT_ACTIVE",
    }
    assert services.verify_assignment(
        vehicle_id=uuid4(), driver_id=compliant_driver.pk
    ) == {
        "status": "UNKNOWN", "reason_code": "RECORD_NOT_FOUND",
    }


def test_failed_upload_removes_file(vehicle, owner_user, private_media):
    expiry = timezone.now().date() + timedelta(days=10)
    services.create_document(
        actor=owner_user, vehicle_id=vehicle.pk, type="OPERATING_PERMIT",
        expires_on=expiry, file=pdf_upload(),
    )
    before = set(private_media.rglob("*"))
    with pytest.raises(Conflict):
        services.create_document(
            actor=owner_user, vehicle_id=vehicle.pk, type="OPERATING_PERMIT",
            expires_on=expiry, file=pdf_upload(),
        )
    assert set(private_media.rglob("*")) == before


def test_orphan_cleanup_preserves_referenced_and_recent_files(vehicle, owner_user, private_media):
    import os

    referenced = "registry/documents/referenced.pdf"
    for name in (referenced, "registry/documents/old.pdf", "registry/documents/recent.pdf"):
        private_storage.save(name, pdf_upload())
    old = (timezone.now()-timedelta(days=2)).timestamp()
    for name in (referenced, "registry/documents/old.pdf"):
        os.utime(private_storage.path(name), (old, old))
    Document.objects.create(
        vehicle=vehicle, type="OPERATING_PERMIT", file=referenced,
        expires_on=timezone.now().date(), uploaded_by=owner_user,
    )
    call_command("cleanup_registry_uploads", stdout=StringIO())
    assert private_storage.exists("registry/documents/old.pdf")
    call_command("cleanup_registry_uploads", delete=True, stdout=StringIO())
    assert not private_storage.exists("registry/documents/old.pdf")
    assert private_storage.exists(referenced)
    assert private_storage.exists("registry/documents/recent.pdf")
