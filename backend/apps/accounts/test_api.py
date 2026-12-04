from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from ipaddress import IPv6Address
from threading import Barrier
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.contrib import admin
from django.contrib.auth.models import AnonymousUser
from django.core.management import call_command
from django.db import IntegrityError, connection, connections, transaction
from django.db.migrations.executor import MigrationExecutor
from django.urls import reverse
from redis import ConnectionError as RedisConnectionError
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.accounts.admin import AccountUserAdmin
from apps.accounts.models import User, UserRole
from apps.accounts.permissions import HasRole, IsCurrentUser
from apps.accounts.selectors import get_user_role
from apps.accounts.throttles import LoginThrottle

pytestmark = pytest.mark.django_db

REGISTER = reverse("accounts_api:register")
LOGIN = reverse("accounts_api:login")
REFRESH = reverse("accounts_api:refresh")
ME = reverse("accounts_api:me")
ADMIN_USERS = reverse("accounts_api:admin-users")
ADMIN_USER_DETAIL = "/api/v1/auth/admin/users/{id}/"
PASSWORD_RESET_REQUEST = "/api/v1/auth/password-reset/request/"
PASSWORD_RESET_CONFIRM = "/api/v1/auth/password-reset/confirm/"
PASSWORD = "Case-file 5813 violet!"


@pytest.fixture
def client():
    return APIClient(REMOTE_ADDR=str(IPv6Address(uuid4().int)))


def signup(client, **changes):
    data = {"email": "Owner@Example.test", "password": PASSWORD, "role": "OWNER"}
    return client.post(REGISTER, data | changes, format="json")


def assert_error(response, status, code):
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"code", "message", "details"}
    assert body["code"] == code and isinstance(body["details"], dict)
    return body["details"]


@pytest.mark.parametrize("role", [UserRole.OWNER, UserRole.DRIVER])
def test_existing_accounts_login_and_me(client, role):
    user = User.objects.create_user(
        username="owner", email="owner@example.test", password=PASSWORD, role=role
    )
    account = {"id": str(user.pk), "email": user.email, "role": role}
    assert signup(client, role=role).status_code == 403
    assert User.objects.count() == 1
    assert user.check_password(PASSWORD) and user.password != PASSWORD
    assert not user.is_superuser and not user.is_staff
    pair = client.post(LOGIN, {"email": " OWNER@example.TEST ", "password": PASSWORD}, format="json")
    assert pair.status_code == 200 and set(pair.json()) == {"access", "refresh"}
    other = User.objects.create_user(username="other", email="other@example.test")
    client.credentials(HTTP_AUTHORIZATION="Bearer " + pair.json()["access"])
    profile = client.get(ME, {"id": str(other.pk), "email": other.email})
    assert profile.status_code == 200 and profile.json() == account
    assert client.get(f"{ME}{other.pk}/").status_code == 404
    assert client.patch(ME, {"role": "ADMIN"}, format="json").status_code == 405


@pytest.mark.parametrize("role", ["ADMIN", "POLICE", "MUNICIPAL_AGENT", "DECISION_MAKER", "unknown"])
def test_public_roles(client, role):
    assert_error(signup(client, role=role), 403, "PERMISSION_DENIED")
    assert not User.objects.exists()


@pytest.mark.parametrize("field,value", [
    ("is_staff", True), ("is_superuser", True), ("groups", [1]), ("user_permissions", [1]),
    ("password", "12345678"), ("email", "invalid"),
])
def test_invalid_registration(client, field, value):
    assert_error(signup(client, **{field: value}), 403, "PERMISSION_DENIED")
    assert not User.objects.exists()


def test_duplicate_email(client):
    User.objects.create_user(username="owner", email="owner@example.test", password=PASSWORD)
    assert_error(signup(client, email=" OWNER@example.test "), 403, "PERMISSION_DENIED")
    assert User.objects.count() == 1


def test_password_reset_request_and_confirm_are_generic_and_work(
    client, settings, mailoutbox
):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.DEFAULT_FROM_EMAIL = "noreply@mobi501.test"
    user = User.objects.create_user(
        username="reset-owner",
        email="reset-owner@example.test",
        password=PASSWORD,
        role=UserRole.OWNER,
    )

    unknown = client.post(
        PASSWORD_RESET_REQUEST,
        {"email": "unknown@example.test"},
        format="json",
    )
    known = client.post(
        PASSWORD_RESET_REQUEST,
        {"email": "RESET-OWNER@EXAMPLE.TEST"},
        format="json",
    )
    assert unknown.status_code == known.status_code == 200
    assert set(known.json()) == {"detail"}
    assert len(mailoutbox) == 1

    body = mailoutbox[0].body
    uid = body.split("uid=", 1)[1].split("&", 1)[0]
    token = body.split("token=", 1)[1].strip()
    new_password = "New-reset 2026!"
    confirmed = client.post(
        PASSWORD_RESET_CONFIRM,
        {"uid": uid, "token": token, "new_password": new_password},
        format="json",
    )
    assert confirmed.status_code == 200
    user.refresh_from_db()
    assert user.check_password(new_password)

    replay = client.post(
        PASSWORD_RESET_CONFIRM,
        {"uid": uid, "token": token, "new_password": "Replay-reset 2026!"},
        format="json",
    )
    assert replay.status_code == 400


def test_invalid_credentials_and_inactive_account(client):
    User.objects.create_user(
        username="owner", email="owner@example.test", password=PASSWORD
    )
    for email in ("unknown@example.test", "owner@example.test"):
        response = client.post(LOGIN, {"email": email, "password": "incorrect"}, format="json")
        assert assert_error(response, 401, "AUTHENTICATION_ERROR") == {}
    user = User.objects.get()
    for token in (None, "invalid", str(RefreshToken.for_user(user))):
        if token:
            client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        assert_error(client.get(ME), 401, "AUTHENTICATION_ERROR")
    expired = AccessToken.for_user(user)
    expired.set_exp(lifetime=timedelta(minutes=-1))
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {expired}")
    assert_error(client.get(ME), 401, "AUTHENTICATION_ERROR")
    access = AccessToken.for_user(user)
    refresh = RefreshToken.for_user(user)
    user.is_active = False
    user.save(update_fields=["is_active"])
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    assert_error(client.get(ME), 401, "AUTHENTICATION_ERROR")
    assert_error(client.post(LOGIN, {"email": user.email, "password": PASSWORD}, format="json"),
                 401, "AUTHENTICATION_ERROR")
    assert_error(client.post(REFRESH, {"refresh": str(refresh)}, format="json"),
                 401, "AUTHENTICATION_ERROR")
    user.delete()
    assert_error(client.post(REFRESH, {"refresh": str(refresh)}, format="json"),
                 401, "AUTHENTICATION_ERROR")


def test_rotation(client):
    user = User.objects.create_user(username="driver", email="driver@example.test")
    first = RefreshToken.for_user(user)
    response = client.post(REFRESH, {"refresh": str(first)}, format="json")
    assert response.status_code == 200 and set(response.json()) == {"refresh", "access"}
    second = response.json()["refresh"]
    assert second != str(first)
    client.credentials(HTTP_AUTHORIZATION="Bearer " + response.json()["access"])
    assert client.get(ME).json()["id"] == str(user.pk)
    assert client.post(REFRESH, {"refresh": second}, format="json").status_code == 200
    expired = RefreshToken.for_user(user)
    expired.set_exp(lifetime=timedelta(minutes=-1))
    for bad in (str(first), str(expired), str(first.access_token), "invalid"):
        assert_error(client.post(REFRESH, {"refresh": bad}, format="json"),
                     401, "AUTHENTICATION_ERROR")


def test_login_rate_limit_with_redis(client, monkeypatch):
    monkeypatch.setattr("apps.accounts.throttles.time", lambda: 1720000000)
    for _ in range(LoginThrottle.limit):
        assert client.post(LOGIN, {}, format="json").status_code == 400
    response = client.post(LOGIN, {}, format="json", HTTP_X_FORWARDED_FOR="192.0.2.99")
    assert_error(response, 429, "THROTTLED")
    assert 0 < int(response["Retry-After"]) <= 60
    monkeypatch.setattr("apps.accounts.throttles.time", lambda: 1720000060)
    assert client.post(LOGIN, {}, format="json").status_code == 400


def test_throttle_backend_down(client, monkeypatch):
    def unavailable():
        raise RedisConnectionError()

    monkeypatch.setattr(LoginThrottle.redis, "pipeline", unavailable)
    assert_error(client.post(LOGIN, {}, format="json"), 503, "DEPENDENCY_UNAVAILABLE")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("operation", ["register", "refresh"])
def test_concurrent_requests(operation):
    data = {"email": "same@example.test", "password": PASSWORD, "role": "DRIVER"}
    url = REGISTER
    if operation == "refresh":
        user = User.objects.create_user(username="owner", email="owner@example.test")
        data = {"refresh": str(RefreshToken.for_user(user))}
        url = REFRESH
    barrier = Barrier(2)

    def submit():
        try:
            barrier.wait(timeout=10)
            return APIClient().post(url, data, format="json").status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(lambda _: submit(), range(2)))
    assert statuses == ([403, 403] if operation == "register" else [200, 401])
    assert User.objects.count() == (0 if operation == "register" else 1)


def test_role_and_object_permissions_and_admin():
    call_command("loaddata", "accounts_demo", verbosity=0)
    call_command("loaddata", "accounts_demo", verbosity=0)
    owner = User.objects.get(role=UserRole.OWNER)
    driver = User.objects.get(role=UserRole.DRIVER)
    assert not owner.has_usable_password() and not driver.has_usable_password()
    owner.is_staff = True
    req = SimpleNamespace(user=owner)
    view = SimpleNamespace(allowed_roles=(UserRole.OWNER,))
    assert get_user_role(owner) == UserRole.OWNER
    assert HasRole().has_permission(req, view)
    assert not HasRole().has_permission(req, SimpleNamespace())
    assert IsCurrentUser().has_object_permission(req, view, owner)
    assert not IsCurrentUser().has_object_permission(req, view, driver)
    panel = AccountUserAdmin(User, admin.site)
    assert not panel.has_add_permission(req) and not panel.has_change_permission(req, driver)
    for user in [driver, AnonymousUser()]:
        assert not HasRole().has_permission(SimpleNamespace(user=user), view)
    owner.is_active = False
    assert get_user_role(owner) is None
    root = User.objects.create_superuser("root", "root@example.test", PASSWORD)
    assert get_user_role(root) == UserRole.ADMIN
    assert panel.has_add_permission(SimpleNamespace(user=root))
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.filter(pk=driver.pk).update(role="invalid")


@pytest.mark.django_db(transaction=True)
def test_migration_preserves_core_users():
    before = [("accounts", "0001_initial")]
    executor = MigrationExecutor(connection)
    latest = executor.loader.graph.leaf_nodes()
    executor.migrate(before)
    try:
        old = executor.loader.project_state(before).apps.get_model("accounts", "User")
        ordinary = old.objects.create(username="old", email="old@example.test", is_staff=True)
        root = old.objects.create(username="root", email="root@example.test", is_superuser=True)
    finally:
        MigrationExecutor(connection).migrate(latest)
    assert User.objects.get(pk=ordinary.pk).role == UserRole.OWNER
    assert User.objects.get(pk=root.pk).role == UserRole.ADMIN


def test_admin_provisions_officer(client):
    root = User.objects.create_superuser("root", "root@example.test", PASSWORD)
    client.force_login(root)
    response = client.post(reverse("admin:accounts_user_add"), {
        "username": "officer", "email": "officer@example.test", "role": "POLICE",
        "usable_password": "true", "password1": PASSWORD, "password2": PASSWORD,
    })
    assert response.status_code == 302
    officer = User.objects.get(username="officer")
    assert officer.role == UserRole.POLICE and officer.check_password(PASSWORD)
    assert not officer.is_staff and not officer.is_superuser
    result = client.post(LOGIN, {"email": officer.email, "password": PASSWORD}, format="json")
    assert result.status_code == 200
    client.credentials(HTTP_AUTHORIZATION="Bearer " + result.json()["access"])
    assert client.get(ME).json()["role"] == "POLICE"


def test_openapi_contract_and_methods(client):
    root = User.objects.create_superuser("root", "root@example.test", PASSWORD)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(root)}")
    schema = client.get(reverse("core_api:schema")).json()
    accounts = {url: path for url, path in schema["paths"].items() if "/auth/" in url}
    assert set(accounts) == {
        REGISTER,
        LOGIN,
        REFRESH,
        ME,
        ADMIN_USERS,
        ADMIN_USER_DETAIL,
        PASSWORD_RESET_REQUEST,
        PASSWORD_RESET_CONFIRM,
    }
    assert set(accounts[ADMIN_USERS]) == {"get", "post"}
    assert set(accounts[ADMIN_USER_DETAIL]) == {"get", "put", "patch", "delete"}
    for url, method in [(REGISTER, "post"), (LOGIN, "post"), (REFRESH, "post"), (ME, "get")]:
        assert list(accounts[url]) == [method]
        wrong_method = client.post if method == "get" else client.get
        assert_error(wrong_method(url), 405, "METHOD_NOT_ALLOWED")
