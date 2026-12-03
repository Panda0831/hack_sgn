from datetime import timedelta
from uuid import UUID

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, OperationalError, connection, transaction
from django.urls import reverse
from drf_spectacular.validation import validate_schema
from rest_framework import exceptions, serializers, status
from rest_framework.request import Request
from rest_framework.test import APIClient, APIRequestFactory
from rest_framework_simplejwt.tokens import AccessToken

from apps.core import api
from apps.core.errors import Conflict, api_exception_handler
from apps.core.events import domain_event, publish_event
from apps.core.middleware import api_timezone
from apps.core.pagination import StandardPagination


@pytest.fixture
def client():
    return APIClient()


@pytest.mark.django_db
def test_health(client):
    response = client.get(reverse("core_api:health"), HTTP_AUTHORIZATION="Bearer obsolete")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
    with connection.cursor() as cursor:
        cursor.execute("SELECT ST_SRID(ST_SetSRID(ST_MakePoint(49.4, -18.1), 4326))")
        assert cursor.fetchone() == (4326,)


def test_health_database_failure(client, monkeypatch):
    def unavailable():
        raise OperationalError("private diagnostic")

    monkeypatch.setattr(api.connection, "cursor", unavailable)
    response = client.get(reverse("core_api:health"))
    assert response.status_code == 503
    assert response.json() == {
        "code": "DEPENDENCY_UNAVAILABLE", "message": "Dépendance indisponible", "details": {}
    }


def test_health_rejects_writes(client):
    response = client.post(reverse("core_api:health"))
    assert response.status_code == 405
    assert response.json()["code"] == "METHOD_NOT_ALLOWED"
    assert response["Allow"] == "GET"


@pytest.mark.django_db
def test_schema_and_swagger_permissions(client):
    schema_url = reverse("core_api:schema")
    swagger_url = reverse("swagger")
    for url in (schema_url, swagger_url):
        assert client.get(url).status_code == 401
    assert client.get(schema_url).json()["details"] == {}

    user = get_user_model().objects.create_user(username="agent", email="agent@example.test")
    token = AccessToken.for_user(user)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert client.get(schema_url).status_code == 403
    assert client.get(swagger_url).status_code == 403

    user.is_staff = True
    user.save()
    response = client.get(schema_url, HTTP_ACCEPT="application/json")
    assert response.status_code == 200
    schema = response.json()
    validate_schema(schema)
    assert schema["openapi"] == "3.0.3"
    assert schema["info"] == {"title": "Mobi501", "version": "1.0"}
    for url in (schema_url, reverse("core_api:health")):
        assert list(schema["paths"][url]) == ["get"]
    assert set(schema["paths"][schema_url]["get"]["responses"]) == {"200", "401", "403"}
    assert set(schema["paths"][reverse("core_api:health")]["get"]["responses"]) == {"200", "503"}
    response = client.get(swagger_url)
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/html")
    assert schema_url.encode() in response.content
    assert client.post(schema_url).status_code == 405

    token.set_exp(lifetime=timedelta(seconds=-1))
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert client.get(schema_url).status_code == 401


@pytest.mark.parametrize(("error", "expected_status", "code", "details"), [
    (exceptions.ValidationError({"email": ["Valeur invalide"]}), 400, "VALIDATION_ERROR",
     {"email": ["Valeur invalide"]}),
    (exceptions.ValidationError("Erreur globale"), 400, "VALIDATION_ERROR", {}),
    (exceptions.NotFound(), 404, "NOT_FOUND", {}),
    (Conflict(), 409, "CONFLICT", {}),
    (exceptions.Throttled(wait=12), 429, "THROTTLED", {}),
])
def test_standard_errors(error, expected_status, code, details):
    response = api_exception_handler(error, {})
    assert response.status_code == expected_status
    assert response.data["code"] == code
    assert response.data["details"] == details
    assert isinstance(response.data["message"], str)
    if expected_status == status.HTTP_429_TOO_MANY_REQUESTS:
        assert response["Retry-After"] == "12"


@pytest.mark.django_db
def test_pagination():
    User = get_user_model()
    User.objects.bulk_create([
        User(username=f"demo-{i}", email=f"demo-{i}@example.test") for i in range(105)
    ])
    queryset = User.objects.order_by("is_active")
    paginator = StandardPagination()
    factory = APIRequestFactory()
    page = paginator.paginate_queryset(queryset, Request(factory.get("/")))
    assert len(page) == 20
    first = paginator.get_paginated_response([str(user.pk) for user in page]).data
    assert set(first) == {"count", "next", "previous", "results"}
    assert first["previous"] is None and first["next"]
    assert first["count"] == 105
    request = Request(factory.get("/", {"page_size": 200}))
    assert len(paginator.paginate_queryset(queryset, request)) == 100
    request = Request(factory.get("/", {"page_size": 200, "page": 2}))
    last = paginator.paginate_queryset(queryset, request)
    assert [u.pk for u in last] == list(queryset.order_by("pk").values_list("pk", flat=True)[100:])


@pytest.mark.django_db(transaction=True)
def test_events_commit_and_rollback():
    received = []

    def collect(sender, event, **kwargs):
        received.append(event)

    domain_event.connect(collect)
    try:
        with transaction.atomic():
            payload = {"document_id": "test-document"}
            event_id = publish_event("document.validated", payload=payload)
            payload.clear()
            with pytest.raises(ValueError), transaction.atomic():
                publish_event("document.rejected", payload={})
                raise ValueError
            assert received == []
        assert [item["event_id"] for item in received] == [str(event_id)]
        assert received[0]["payload"] == {"document_id": "test-document"}
        assert received[0]["occurred_at"].endswith("+00:00")
    finally:
        domain_event.disconnect(collect)


@pytest.mark.django_db
def test_user_and_fixture():
    call_command("loaddata", "core_demo", verbosity=0)
    call_command("loaddata", "core_demo", verbosity=0)
    User = get_user_model()
    fixture = User.objects.get()
    assert isinstance(fixture.pk, UUID)
    assert not fixture.has_usable_password() and not fixture.is_active
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user(username="other", email=fixture.email.upper())


def test_api_datetimes_are_utc():
    from datetime import UTC, datetime

    request = APIRequestFactory().get("/api/v1/example/")
    instant = datetime(2026, 12, 2, 7, 0, tzinfo=UTC)
    render = api_timezone(lambda request: serializers.DateTimeField().to_representation(instant))
    assert render(request) == "2026-12-02T07:00:00Z"


def test_unknown_api_route(client):
    response = client.get("/api/v1/route-inconnue/")
    assert response.status_code == 404
    assert response.json() == {"code": "NOT_FOUND", "message": "Ressource introuvable", "details": {}}


def test_cors_preflight(settings, client):
    settings.CORS_ALLOWED_ORIGINS = ["http://localhost:4200"]
    for origin, allowed in [("http://localhost:4200", True), ("http://example.test", False)]:
        response = client.options(reverse("core_api:health"), HTTP_ORIGIN=origin,
                                  HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET")
        assert (response.get("access-control-allow-origin") == origin) is allowed
