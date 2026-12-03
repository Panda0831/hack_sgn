import pytest


@pytest.fixture(autouse=True)
def prevent_notification_broker_calls(monkeypatch):
    monkeypatch.setattr(
        "apps.notifications.signals.process_domain_event.delay",
        lambda event: None,
    )
