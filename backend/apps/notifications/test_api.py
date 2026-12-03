import logging
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.conf import settings
from django.contrib.gis.geos import Point
from django.db import transaction
from django.utils import timezone
from kombu.exceptions import OperationalError

from apps.accounts.models import UserRole
from apps.control.models import Inspection, InspectionResult
from apps.core.events import publish_event
from apps.notifications.event_handlers import (
    InvalidNotificationEvent,
    consume_domain_event,
)
from apps.notifications.models import Notification, NotificationType
from apps.notifications.services import create_expiry_reminders
from apps.notifications.tasks import process_domain_event
from apps.registry.models import (
    Assignment,
    Document,
    DocumentType,
    Driver,
    Owner,
    Status,
    Vehicle,
    VehicleType,
)

pytestmark = pytest.mark.django_db


def _notification(*, recipient, key, read_at=None):
    return Notification.objects.create(
        recipient=recipient,
        type=NotificationType.REPORT_READY,
        message="Rapport disponible.",
        reference_id=uuid4(),
        deduplication_key=key,
        read_at=read_at,
    )


def _event(event_type, payload):
    return {
        "event_id": str(uuid4()),
        "event_type": event_type,
        "payload": payload,
    }


def test_list_and_unread_count_only_expose_authenticated_recipient(
    client, make_user
):
    recipient = make_user()
    other = make_user()
    own = _notification(recipient=recipient, key="own")
    _notification(recipient=recipient, key="read", read_at=timezone.now())
    _notification(recipient=other, key="other")

    client.force_authenticate(recipient)
    response = client.get("/api/v1/notifications/")
    assert response.status_code == 200
    assert response.json()["count"] == 2
    assert {item["id"] for item in response.json()["results"]} == {
        str(own.pk),
        str(Notification.objects.get(recipient=recipient, deduplication_key="read").pk),
    }

    unread = client.get("/api/v1/notifications/?unread=true")
    assert unread.status_code == 200
    assert unread.json()["count"] == 1
    assert unread.json()["results"][0]["id"] == str(own.pk)
    assert client.get("/api/v1/notifications/unread-count/").json() == {"count": 1}
    page = client.get("/api/v1/notifications/?page_size=1")
    assert page.status_code == 200
    assert len(page.json()["results"]) == 1
    assert page.json()["next"]
    assert client.get("/api/v1/notifications/?unread=maybe").status_code == 400


def test_list_requires_authentication_and_rejects_write_method(client, make_user):
    assert client.get("/api/v1/notifications/").status_code == 401
    recipient = make_user(UserRole.OWNER)
    client.force_authenticate(recipient)
    assert client.post("/api/v1/notifications/", {}, format="json").status_code == 405


def test_read_is_idempotent_and_cannot_access_another_recipient(
    client, make_user
):
    recipient = make_user()
    other = make_user()
    own = _notification(recipient=recipient, key="own")
    foreign = _notification(recipient=other, key="foreign")
    client.force_authenticate(recipient)

    assert (
        client.post(f"/api/v1/notifications/{foreign.pk}/read/").status_code
        == 404
    )
    first = client.post(f"/api/v1/notifications/{own.pk}/read/")
    second = client.post(f"/api/v1/notifications/{own.pk}/read/")
    assert first.status_code == second.status_code == 200
    assert first.json()["read_at"] == second.json()["read_at"]
    assert Notification.objects.get(pk=own.pk).read_at is not None
    assert Notification.objects.get(pk=foreign.pk).read_at is None


def test_read_all_updates_only_current_users_unread_notifications(
    client, make_user
):
    recipient = make_user()
    other = make_user()
    _notification(recipient=recipient, key="first")
    _notification(recipient=recipient, key="already-read", read_at=timezone.now())
    foreign = _notification(recipient=other, key="foreign")
    client.force_authenticate(recipient)

    first = client.post("/api/v1/notifications/read-all/")
    second = client.post("/api/v1/notifications/read-all/")
    assert first.status_code == second.status_code == 200
    assert first.json() == {"updated_count": 1}
    assert second.json() == {"updated_count": 0}
    assert Notification.objects.get(pk=foreign.pk).read_at is None


@pytest.mark.parametrize(
    ("event_type", "decision", "expected_type"),
    (
        (
            "document.validated",
            "APPROVE",
            NotificationType.DOCUMENT_VALIDATED,
        ),
        (
            "document.rejected",
            "REJECT",
            NotificationType.DOCUMENT_REJECTED,
        ),
    ),
)
def test_document_events_verify_recipient_and_deduplicate(
    make_user, event_type, decision, expected_type
):
    owner_user = make_user()
    other_user = make_user()
    owner = Owner.objects.create(user=owner_user, status=Status.ACTIVE)
    vehicle = Vehicle.objects.create(
        owner=owner,
        registration_number="NT-100-001",
        type=VehicleType.TUK_TUK,
        status=Status.ACTIVE,
    )
    document = Document.objects.create(
        vehicle=vehicle,
        type=DocumentType.INSURANCE,
        expires_on=timezone.localdate() + timedelta(days=30),
        file="notifications/document.pdf",
        status=Status.ACTIVE,
        uploaded_by=owner_user,
    )
    event = _event(
        event_type,
        {
            "entity_type": "DOCUMENT",
            "document_id": str(document.pk),
            "recipient_id": str(owner_user.pk),
            "decision": decision,
        },
    )

    assert consume_domain_event(event) == 1
    assert consume_domain_event(event) == 0
    notice = Notification.objects.get()
    assert notice.recipient == owner_user
    assert notice.type == expected_type
    assert notice.reference_id == document.pk

    event["payload"]["recipient_id"] = str(other_user.pk)
    with pytest.raises(InvalidNotificationEvent):
        consume_domain_event(event)
    assert Notification.objects.count() == 1


def test_assignment_event_routes_to_vehicle_owner_and_driver(make_user):
    owner_user = make_user()
    driver_user = make_user(UserRole.DRIVER)
    owner = Owner.objects.create(user=owner_user, status=Status.ACTIVE)
    driver = Driver.objects.create(user=driver_user, status=Status.ACTIVE)
    vehicle = Vehicle.objects.create(
        owner=owner,
        registration_number="NT-200-001",
        type=VehicleType.TUK_TUK,
        status=Status.ACTIVE,
    )
    assignment = Assignment.objects.create(
        vehicle=vehicle,
        driver=driver,
        starts_at=timezone.now(),
        created_by=owner_user,
    )
    event = _event(
        "assignment.created",
        {
            "assignment_id": str(assignment.pk),
            "vehicle_id": str(vehicle.pk),
            "driver_id": str(driver.pk),
        },
    )

    assert consume_domain_event(event) == 2
    assert set(Notification.objects.values_list("recipient_id", flat=True)) == {
        owner_user.pk,
        driver_user.pk,
    }
    assert consume_domain_event(event) == 0


def test_inspection_event_notifies_subjects_not_the_inspector(make_user):
    owner_user = make_user()
    driver_user = make_user(UserRole.DRIVER)
    police_user = make_user(UserRole.POLICE)
    owner = Owner.objects.create(user=owner_user, status=Status.ACTIVE)
    driver = Driver.objects.create(user=driver_user, status=Status.ACTIVE)
    vehicle = Vehicle.objects.create(
        owner=owner,
        registration_number="NT-300-001",
        type=VehicleType.CYCLO_POUSSE,
        status=Status.ACTIVE,
    )
    inspection = Inspection.objects.create(
        client_id=uuid4(),
        vehicle=vehicle,
        driver=driver,
        agent=police_user,
        inspected_at=timezone.now(),
        location=Point(49.4, -18.15, srid=4326),
        result=InspectionResult.UNKNOWN,
        reason_codes=[],
        payload_hash="a" * 64,
    )

    assert (
        consume_domain_event(
            _event(
                "inspection.created",
                {
                    "inspection_id": str(inspection.pk),
                    "agent_id": str(police_user.pk),
                },
            )
        )
        == 2
    )
    assert set(Notification.objects.values_list("recipient_id", flat=True)) == {
        owner_user.pk,
        driver_user.pk,
    }


@pytest.mark.parametrize(
    ("event_type", "reference_key"),
    (("anomaly.detected", "reference_id"), ("report.ready", "report_id")),
)
def test_municipal_events_require_a_verified_recipient(
    make_user, event_type, reference_key
):
    municipal_user = make_user(UserRole.MUNICIPAL_AGENT)
    event_name = "anomaly_type" if event_type == "anomaly.detected" else None
    payload = {"recipient_id": str(municipal_user.pk), reference_key: str(uuid4())}
    if event_name:
        payload[event_name] = "DUPLICATE_REGISTRATION"

    assert consume_domain_event(_event(event_type, payload)) == 1
    assert Notification.objects.get().recipient == municipal_user

    owner_user = make_user()
    payload["recipient_id"] = str(owner_user.pk)
    with pytest.raises(InvalidNotificationEvent):
        consume_domain_event(_event(event_type, payload))
    assert Notification.objects.count() == 1


def test_events_are_enqueued_only_after_commit_and_rollback_discards_them(
    django_capture_on_commit_callbacks,
):
    with patch("apps.notifications.signals.process_domain_event.delay") as enqueue:
        with django_capture_on_commit_callbacks(execute=True):
            with transaction.atomic():
                publish_event("report.ready", payload={})
                enqueue.assert_not_called()
        enqueue.assert_called_once()

        enqueue.reset_mock()
        with pytest.raises(RuntimeError):
            with transaction.atomic():
                publish_event("report.ready", payload={})
                raise RuntimeError("rollback")
        enqueue.assert_not_called()


def test_broker_failure_is_logged_and_bounded_retry_is_configured(
    django_capture_on_commit_callbacks, caplog
):
    with patch(
        "apps.notifications.signals.process_domain_event.delay",
        side_effect=OperationalError("broker unavailable"),
    ):
        with caplog.at_level(logging.ERROR):
            with django_capture_on_commit_callbacks(execute=True):
                publish_event("report.ready", payload={})
    assert "Could not enqueue notification event report.ready" in caplog.text
    assert process_domain_event.max_retries == 3


def test_expiry_reminders_are_local_date_based_and_idempotent(make_user):
    today = timezone.localdate()
    owner_user = make_user()
    driver_user = make_user(UserRole.DRIVER)
    owner = Owner.objects.create(user=owner_user, status=Status.ACTIVE)
    driver = Driver.objects.create(user=driver_user, status=Status.ACTIVE)
    vehicle = Vehicle.objects.create(
        owner=owner,
        registration_number="NT-400-001",
        type=VehicleType.TUK_TUK,
        status=Status.ACTIVE,
    )
    for days in (30, 7, 1, 0, 2, 31):
        Document.objects.create(
            vehicle=vehicle,
            type=DocumentType.INSURANCE,
            expires_on=today + timedelta(days=days),
            file=f"notifications/insurance-{days}.pdf",
            status=Status.ACTIVE,
            uploaded_by=owner_user,
        )
    Document.objects.create(
        driver=driver,
        type=DocumentType.DRIVER_LICENSE,
        expires_on=today,
        file="notifications/driver-license.pdf",
        status=Status.ACTIVE,
        uploaded_by=driver_user,
    )

    assert create_expiry_reminders(today=today) == 5
    assert create_expiry_reminders(today=today) == 0
    assert Notification.objects.count() == 5
    assert set(Notification.objects.values_list("recipient_id", flat=True)) == {
        owner_user.pk,
        driver_user.pk,
    }
    assert Notification.objects.filter(
        recipient=owner_user,
        reference_id__in=Document.objects.filter(
            vehicle=vehicle,
            expires_on__in=[
                today + timedelta(days=value) for value in (30, 7, 1, 0)
            ],
        ).values("id"),
    ).count() == 4


def test_reminders_are_scheduled_at_seven_local_time():
    schedule = settings.CELERY_BEAT_SCHEDULE[
        "notifications-expiry-reminders-daily"
    ]["schedule"]
    assert settings.CELERY_TIMEZONE == "Indian/Antananarivo"
    assert schedule.hour == {7}
    assert schedule.minute == {0}
