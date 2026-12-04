import os
import uuid
import hashlib
from datetime import timedelta

from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User, UserRole
from apps.control.models import Inspection, InspectionResult, QRCode, SubjectType
from apps.control.services import issue_qr
from apps.mobility.models import Shift, TrafficCount, TrafficDuration
from apps.notifications.models import Notification, NotificationType
from apps.ai_agents.models import AgentName, AgentRun, AgentRunStatus
from apps.registry.models import (
    Assignment,
    Document,
    DocumentType,
    Driver,
    IssuedDocument,
    IssuedDocumentAudit,
    IssuedDocumentAction,
    IssuedDocumentStatus,
    IssuedDocumentType,
    Owner,
    Status,
    Vehicle,
    VehicleType,
)


class Command(BaseCommand):
    help = "Crée des données Mobi501 de démonstration (idempotent)."

    @transaction.atomic
    def handle(self, *args, **options):
        owner_user, _ = User.objects.update_or_create(
            email="demo-owner@mobi501.test",
            defaults={
                "username": "demo-owner",
                "role": UserRole.OWNER,
            },
        )
        owner_user.set_password(os.environ.get("DEMO_OWNER_PASSWORD") or "Mobi501-Owner-5813")
        owner_user.save(update_fields=["password"])

        driver_user, _ = User.objects.update_or_create(
            email="demo-driver@mobi501.test",
            defaults={
                "username": "demo-driver",
                "role": UserRole.DRIVER,
            },
        )
        driver_user.set_password(os.environ.get("DEMO_DRIVER_PASSWORD") or "Mobi501-Driver-5813")
        driver_user.save(update_fields=["password"])

        police_user, _ = User.objects.update_or_create(
            email="demo-police@mobi501.test",
            defaults={
                "username": "demo-police",
                "role": UserRole.POLICE,
            },
        )
        police_user.set_password(os.environ.get("DEMO_POLICE_PASSWORD") or "Mobi501-Police-5813")
        police_user.save(update_fields=["password"])

        agent_user, _ = User.objects.update_or_create(
            email="demo-agent@mobi501.test",
            defaults={
                "username": "demo-agent",
                "role": UserRole.MUNICIPAL_AGENT,
            },
        )
        agent_user.set_password(os.environ.get("DEMO_AGENT_PASSWORD") or "Mobi501-Agent-5813")
        agent_user.save(update_fields=["password"])

        owner, _ = Owner.objects.update_or_create(
            user=owner_user,
            defaults={"first_name": "Demo", "last_name": "Owner", "status": Status.ACTIVE},
        )
        driver, _ = Driver.objects.update_or_create(
            user=driver_user,
            defaults={"first_name": "Rado", "last_name": "M.", "status": Status.ACTIVE},
        )
        vehicle, _ = Vehicle.objects.update_or_create(
            owner=owner,
            registration_number="TMM-501",
            defaults={
                "type": VehicleType.TUK_TUK,
                "declared_zone": "Toamasina I",
                "status": Status.ACTIVE,
            },
        )
        Document.objects.update_or_create(
            vehicle=vehicle,
            type=DocumentType.OPERATING_PERMIT,
            expires_on=timezone.localdate() + timedelta(days=30),
            defaults={
                "file": "registry/documents/mobi501-demo-operating-permit.pdf",
                "status": Status.ACTIVE,
                "uploaded_by": owner_user,
            },
        )
        assignment, _ = Assignment.objects.update_or_create(
            vehicle=vehicle,
            driver=driver,
            starts_at=timezone.now() - timedelta(days=1),
            defaults={
                "ends_at": None,
                "created_by": agent_user,
            },
        )

        vehicle_qr = (
            QRCode.objects.filter(
                subject_type=SubjectType.VEHICLE,
                vehicle=vehicle,
                revoked_at__isnull=True,
            ).first()
        )
        if vehicle_qr is None:
            vehicle_qr = issue_qr(
                actor=agent_user,
                subject_type=SubjectType.VEHICLE,
                subject_id=vehicle.pk,
            )

        driver_qr = (
            QRCode.objects.filter(
                subject_type=SubjectType.DRIVER,
                driver=driver,
                revoked_at__isnull=True,
            ).first()
        )
        if driver_qr is None:
            driver_qr = issue_qr(
                actor=agent_user,
                subject_type=SubjectType.DRIVER,
                subject_id=driver.pk,
            )

        TrafficCount.objects.update_or_create(
            agent=police_user,
            started_at=timezone.now().replace(minute=0, second=0, microsecond=0),
            defaults={
                "duration_minutes": 15,
                "tuk_count": 18,
                "cyclo_count": 7,
                "zone": "Toamasina I",
                "location": Point(49.402, -18.149, srid=4326),
            },
        )

        admin_user, admin_created = User.objects.update_or_create(
            email="admin@mobi501.test",
            defaults={
                "username": "mobi501-admin",
                "role": UserRole.ADMIN,
                "is_staff": True,
                "is_superuser": True,
                "is_active": True,
            },
        )
        admin_user.set_password(os.environ.get("DEMO_ADMIN_PASSWORD") or "Mobi501-Admin-5813")
        admin_user.save(
            update_fields=["password", "is_staff", "is_superuser", "is_active", "role"]
        )

        role_specs = (
            (UserRole.OWNER, "owner"),
            (UserRole.DRIVER, "driver"),
            (UserRole.POLICE, "police"),
            (UserRole.MUNICIPAL_AGENT, "agent"),
            (UserRole.DECISION_MAKER, "decision"),
        )
        test_users = {UserRole.ADMIN: [admin_user]}
        for role, slug in role_specs:
            test_users[role] = []
            for index in range(1, 51):
                email = f"test-{slug}-{index:02d}@mobi501.test"
                user, _ = User.objects.update_or_create(
                    email=email,
                    defaults={
                        "username": f"test-{slug}-{index:02d}",
                        "role": role,
                        "is_active": True,
                    },
                )
                user.set_password("Mobi501-Test-5813")
                user.save(update_fields=["password", "role", "is_active"])
                test_users[role].append(user)

        owners = [owner]
        drivers = [driver]
        vehicles = [vehicle]
        assignments_list = [assignment]
        police_users = [police_user, *test_users[UserRole.POLICE]]

        for index in range(1, 50):
            owner_user_test = test_users[UserRole.OWNER][index - 1]
            profile_owner, _ = Owner.objects.update_or_create(
                user=owner_user_test,
                defaults={
                    "first_name": f"Proprietaire",
                    "last_name": f"Test {index:02d}",
                    "status": Status.ACTIVE,
                },
            )
            owners.append(profile_owner)

            driver_user_test = test_users[UserRole.DRIVER][index - 1]
            profile_driver, _ = Driver.objects.update_or_create(
                user=driver_user_test,
                defaults={
                    "first_name": "Chauffeur",
                    "last_name": f"Test {index:02d}",
                    "status": Status.ACTIVE,
                },
            )
            drivers.append(profile_driver)

            test_vehicle, _ = Vehicle.objects.update_or_create(
                owner=profile_owner,
                registration_number=f"TMM-50{index:02d}",
                defaults={
                    "type": VehicleType.TUK_TUK if index % 2 else VehicleType.CYCLO_POUSSE,
                    "declared_zone": f"Toamasina {(index % 5) + 1}",
                    "status": Status.ACTIVE,
                },
            )
            vehicles.append(test_vehicle)

        for index, test_vehicle in enumerate(vehicles, start=1):
            Document.objects.update_or_create(
                vehicle=test_vehicle,
                type=DocumentType.OPERATING_PERMIT,
                expires_on=timezone.localdate() + timedelta(days=30 + (index % 180)),
                defaults={
                    "file": "registry/documents/mobi501-test-operating-permit.pdf",
                    "status": Status.ACTIVE,
                    "uploaded_by": test_vehicle.owner.user,
                },
            )

        for index, test_vehicle in enumerate(vehicles):
            test_driver = drivers[index % len(drivers)]
            test_assignment, _ = Assignment.objects.update_or_create(
                vehicle=test_vehicle,
                driver=test_driver,
                starts_at=timezone.now() - timedelta(days=index % 30),
                defaults={
                    "ends_at": None,
                    "created_by": agent_user,
                },
            )
            assignments_list.append(test_assignment)

        test_agent = test_users[UserRole.MUNICIPAL_AGENT][0]

        for index, test_vehicle in enumerate(vehicles):
            active_vehicle_qr = QRCode.objects.filter(
                subject_type=SubjectType.VEHICLE,
                vehicle=test_vehicle,
                revoked_at__isnull=True,
            ).first()
            if active_vehicle_qr is None:
                issue_qr(
                    actor=agent_user,
                    subject_type=SubjectType.VEHICLE,
                    subject_id=test_vehicle.pk,
                )

        for index, test_driver in enumerate(drivers):
            active_driver_qr = QRCode.objects.filter(
                subject_type=SubjectType.DRIVER,
                driver=test_driver,
                revoked_at__isnull=True,
            ).first()
            if active_driver_qr is None:
                issue_qr(
                    actor=test_agent,
                    subject_type=SubjectType.DRIVER,
                    subject_id=test_driver.pk,
                )

        for index in range(50):
            test_vehicle = vehicles[index % len(vehicles)]
            test_driver = drivers[index % len(drivers)]
            vehicle_qr = QRCode.objects.filter(
                subject_type=SubjectType.VEHICLE,
                vehicle=test_vehicle,
                revoked_at__isnull=True,
            ).first()
            driver_qr = QRCode.objects.filter(
                subject_type=SubjectType.DRIVER,
                driver=test_driver,
                revoked_at__isnull=True,
            ).first()
            if vehicle_qr is None or driver_qr is None:
                continue

            client_id = uuid.UUID(int=index + 500)
            payload_hash = hashlib.sha256(
                f"mobi501-seed-inspection-{index}".encode()
            ).hexdigest()
            Inspection.objects.update_or_create(
                client_id=client_id,
                defaults={
                    "vehicle": test_vehicle,
                    "driver": test_driver,
                    "vehicle_qr_id": vehicle_qr.pk,
                    "driver_qr_id": driver_qr.pk,
                    "agent": police_users[index % len(police_users)],
                    "inspected_at": timezone.now() - timedelta(hours=index),
                    "location": Point(
                        49.402 + (index % 10) * 0.001,
                        -18.149 - (index % 10) * 0.001,
                        srid=4326,
                    ),
                    "result": InspectionResult.COMPLIANT if index % 4 else InspectionResult.NON_COMPLIANT,
                    "reason_codes": [] if index % 4 else ["VEHICLE_NOT_COMPLIANT"],
                    "payload_hash": payload_hash,
                },
            )

        for index in range(50):
            test_assignment = assignments_list[index % len(assignments_list)]
            Shift.objects.update_or_create(
                assignment=test_assignment,
                started_at=timezone.now() - timedelta(days=index % 20, hours=1),
                defaults={
                    "created_by": test_assignment.driver.user,
                    "ended_at": timezone.now() - timedelta(days=index % 20),
                    "overlap_detected": False,
                },
            )

        for index in range(50):
            police_test = police_users[index % len(police_users)]
            TrafficCount.objects.update_or_create(
                agent=police_test,
                started_at=timezone.now().replace(
                    hour=index % 24,
                    minute=(index % 4) * 15,
                    second=0,
                    microsecond=0,
                ) - timedelta(days=index // 24),
                defaults={
                    "duration_minutes": (
                        TrafficDuration.FIVE
                        if index % 3 == 0
                        else TrafficDuration.TEN
                        if index % 3 == 1
                        else TrafficDuration.FIFTEEN
                    ),
                    "tuk_count": 10 + index,
                    "cyclo_count": 3 + (index % 12),
                    "zone": f"Toamasina {(index % 5) + 1}",
                    "location": Point(
                        49.402 + (index % 10) * 0.001,
                        -18.149 - (index % 10) * 0.001,
                        srid=4326,
                    ),
                },
            )

        for index in range(50):
            recipient = test_users[UserRole.OWNER][index % 50]
            Notification.objects.update_or_create(
                recipient=recipient,
                deduplication_key=f"mobi501-test-notification-{index:02d}",
                defaults={
                    "type": NotificationType.DOCUMENT_VALIDATED,
                    "message": f"Donnée de test Mobi501 #{index + 1}",
                    "reference_id": vehicles[index % len(vehicles)].pk,
                    "read_at": timezone.now() if index % 5 == 0 else None,
                },
            )

        decision_user = test_users[UserRole.DECISION_MAKER][0]
        for index in range(50):
            AgentRun.objects.update_or_create(
                user=decision_user,
                agent=AgentName.ASSISTANT,
                request_data={"seed": f"mobi501-{index:02d}"},
                defaults={
                    "status": AgentRunStatus.SUCCEEDED,
                    "answer": f"Résultat synthétique de test #{index + 1}",
                    "sources": [],
                    "limitations": ["Données de démonstration fictives"],
                    "failure_code": "",
                },
            )

        for index in range(50):
            test_vehicle = vehicles[index % len(vehicles)]
            reference = f"DEMO-50{index:02d}"
            payload_hash = hashlib.sha256(reference.encode()).hexdigest()
            issued, _ = IssuedDocument.objects.update_or_create(
                reference_number=reference,
                defaults={
                    "document_type": IssuedDocumentType.OPERATING_AUTHORIZATION,
                    "vehicle": test_vehicle,
                    "driver": None,
                    "beneficiary": test_vehicle.owner.user,
                    "approved_by": agent_user,
                    "approved_at": timezone.now() - timedelta(days=index % 30),
                    "issued_at": timezone.now() - timedelta(days=index % 30),
                    "expires_at": timezone.now() + timedelta(days=90),
                    "status": IssuedDocumentStatus.ISSUED,
                    "template_version": "demo-v1",
                    "snapshot": {
                        "is_demo": True,
                        "vehicle_id": str(test_vehicle.pk),
                    },
                    "checksum_sha256": payload_hash,
                    "idempotency_key_hash": hashlib.sha256(
                        f"seed-issued-{index}".encode()
                    ).hexdigest(),
                    "payload_hash": payload_hash,
                    "is_demo": True,
                    "generation_attempts": 1,
                },
            )
            IssuedDocumentAudit.objects.update_or_create(
                issued_document=issued,
                action=IssuedDocumentAction.APPROVED,
                actor=agent_user,
                defaults={"reason": "Donnée de démonstration"},
            )

        self.stdout.write(self.style.SUCCESS("Données Mobi501 créées ou mises à jour."))
        self.stdout.write("Compte police : demo-police@mobi501.test")
        self.stdout.write("Compte agent : demo-agent@mobi501.test")
        self.stdout.write(f"Véhicule : {vehicle.registration_number} ({vehicle.pk})")
        self.stdout.write(f"Conducteur : {driver.pk}")
        self.stdout.write(f"Affectation : {assignment.pk}")
