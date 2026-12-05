import pytest
from django.core.management import call_command
from django.db.models import Q
from django.utils import timezone

from apps.registry.models import (
    Assignment,
    Document,
    Driver,
    Owner,
    Status,
    Vehicle,
    VehicleType,
)
from apps.registry.services import get_compliance_status, get_driver_compliance_status

pytestmark = pytest.mark.django_db


def _simulation_vehicles():
    return Vehicle.objects.filter(registration_number__range=("TMM-9001", "TMM-9060"))


def test_load_mobility_simulation_creates_fictional_dossiers(agent_user):
    call_command("load_mobility_simulation")

    vehicles = list(_simulation_vehicles())
    assert len(vehicles) == 60
    assert sum(vehicle.type == VehicleType.TUK_TUK for vehicle in vehicles) == 39
    assert sum(get_compliance_status(vehicle) is True for vehicle in vehicles) == 30
    assert Owner.objects.filter(cin__startswith="SIM-OWNER-").count() == 60
    assert Driver.objects.filter(cin__startswith="SIM-DRIVER-").count() == 60
    assert Assignment.objects.filter(vehicle__in=vehicles, ends_at__isnull=True).count() == 60

    compliant_pairs = 0
    for vehicle in vehicles:
        driver = vehicle.assignments.get(ends_at__isnull=True).driver
        compliant_pairs += (
            get_compliance_status(vehicle) is True
            and get_driver_compliance_status(driver, for_vehicle_type=vehicle.type) is True
        )
    assert compliant_pairs == 30

    documents = Document.objects.filter(file__startswith="registry/simulation/")
    assert documents.count() == 519
    assert documents.filter(status=Status.PENDING).count() == 6
    assert documents.filter(status=Status.REJECTED).count() == 6
    assert documents.filter(expires_on__lt=timezone.localdate()).count() == 12

    sample = documents.filter(vehicle__isnull=False).first()
    with sample.file.open("rb") as file:
        content = file.read()
    assert content.startswith(b"%PDF-1.4")
    assert b"FICTITIOUS DOCUMENT - SIMULATION ONLY" in content

    call_command("load_mobility_simulation")
    assert _simulation_vehicles().count() == 60
    assert Assignment.objects.filter(vehicle__in=_simulation_vehicles(), ends_at__isnull=True).count() == 60
    assert documents.count() == 519
    assert Document.objects.filter(
        Q(owner__cin__startswith="SIM-OWNER-") | Q(driver__cin__startswith="SIM-DRIVER-")
    ).count() == 159
    assert documents.first().uploaded_by == agent_user


def test_load_mobility_simulation_dry_run_does_not_create_records(agent_user):
    call_command("load_mobility_simulation", dry_run=True)

    assert not _simulation_vehicles().exists()
    assert not Owner.objects.filter(cin__startswith="SIM-OWNER-").exists()
    assert not Driver.objects.filter(cin__startswith="SIM-DRIVER-").exists()
