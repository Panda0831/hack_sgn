import hashlib
import os
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User, UserRole
from apps.ai_agents.models import AgentName, AgentRun, AgentRunStatus
from apps.control.models import (
    AuthorityReport,
    AuthorityReportAnalysisStatus,
    AuthorityReportAudit,
    AuthorityReportDecision,
    AuthorityReportStatus,
    FraudSeverity,
    Inspection,
    InspectionResult,
    QRCode,
    ReportReason,
    ReportTargetType,
    SubjectType,
)
from apps.control.services import issue_qr, revoke_qr
from apps.mobility.models import Shift, TrafficCount, TrafficDuration
from apps.notifications.models import Notification, NotificationType
from apps.registry.models import (
    Assignment,
    Document,
    DocumentType,
    Driver,
    IssuedDocument,
    IssuedDocumentAction,
    IssuedDocumentAudit,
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
        if not settings.DEBUG:
            raise CommandError("Les données de démonstration sont réservées au mode DEBUG.")

        owner_user, owner_created = User.objects.update_or_create(
            email="demo-owner@mobi501.test",
            defaults={
                "username": "demo-owner",
                "role": UserRole.OWNER,
            },
        )
        if owner_created:
            owner_user.set_password(os.environ.get("DEMO_OWNER_PASSWORD") or "Mobi501-Owner-5813")
            owner_user.save(update_fields=["password"])

        driver_user, driver_created = User.objects.update_or_create(
            email="demo-driver@mobi501.test",
            defaults={
                "username": "demo-driver",
                "role": UserRole.DRIVER,
            },
        )
        if driver_created:
            driver_user.set_password(os.environ.get("DEMO_DRIVER_PASSWORD") or "Mobi501-Driver-5813")
            driver_user.save(update_fields=["password"])

        police_user, police_created = User.objects.update_or_create(
            email="demo-police@mobi501.test",
            defaults={
                "username": "demo-police",
                "role": UserRole.POLICE,
            },
        )
        if police_created:
            police_user.set_password(os.environ.get("DEMO_POLICE_PASSWORD") or "Mobi501-Police-5813")
            police_user.save(update_fields=["password"])

        agent_user, agent_created = User.objects.update_or_create(
            email="demo-agent@mobi501.test",
            defaults={
                "username": "demo-agent",
                "role": UserRole.MUNICIPAL_AGENT,
            },
        )
        if agent_created:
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
        self.upsert_seed_document(
            target=vehicle,
            target_field="vehicle",
            document_type=DocumentType.OPERATING_PERMIT,
            expires_on=timezone.localdate() + timedelta(days=30),
            file_name="registry/documents/mobi501-demo-operating-permit.pdf",
            status=Status.ACTIVE,
            uploaded_by=owner_user,
        )
        assignment = self.upsert_seed_assignment(
            vehicle=vehicle,
            driver=driver,
            created_by=agent_user,
            starts_at=timezone.now() - timedelta(days=1),
            ends_at=None,
            seed_key="primary",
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

        self.upsert_seed_traffic_count(
            agent=police_user,
            started_at=timezone.now().replace(minute=0, second=0, microsecond=0),
            duration_minutes=TrafficDuration.FIFTEEN,
            tuk_count=18,
            cyclo_count=7,
            zone="Toamasina I",
            location=Point(49.402, -18.149, srid=4326),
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
        if admin_created:
            admin_user.set_password(os.environ.get("DEMO_ADMIN_PASSWORD") or "Mobi501-Admin-5813")
            admin_user.save(update_fields=["password"])
        admin_user.save(update_fields=["is_staff", "is_superuser", "is_active", "role"])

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
                user, created = User.objects.update_or_create(
                    email=email,
                    defaults={
                        "username": f"test-{slug}-{index:02d}",
                        "role": role,
                        "is_active": True,
                    },
                )
                if created:
                    user.set_password("Mobi501-Test-5813")
                    user.save(update_fields=["password"])
                user.save(update_fields=["role", "is_active"])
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
                    "first_name": "Proprietaire",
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
            self.upsert_seed_document(
                target=test_vehicle,
                target_field="vehicle",
                document_type=DocumentType.OPERATING_PERMIT,
                expires_on=timezone.localdate() + timedelta(days=30 + (index % 180)),
                file_name="registry/documents/mobi501-test-operating-permit.pdf",
                status=Status.ACTIVE,
                uploaded_by=test_vehicle.owner.user,
            )

        used_assignments = set()
        for index, test_vehicle in enumerate(vehicles):
            test_driver = drivers[index % len(drivers)]
            test_assignment = self.upsert_seed_assignment(
                vehicle=test_vehicle,
                driver=test_driver,
                created_by=agent_user,
                starts_at=timezone.now() - timedelta(days=index % 30),
                ends_at=None,
                exclude_ids=used_assignments,
                seed_key=f"fleet-{index}",
            )
            used_assignments.add(test_assignment.pk)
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
            self.upsert_seed_shift(
                assignment=test_assignment,
                started_at=timezone.now() - timedelta(days=index % 20, hours=1),
                created_by=test_assignment.driver.user,
                ended_at=timezone.now() - timedelta(days=index % 20),
                overlap_detected=False,
            )

        for index in range(50):
            police_test = police_users[index % len(police_users)]
            started_at = timezone.now().replace(
                    hour=index % 24,
                    minute=(index % 4) * 15,
                    second=0,
                    microsecond=0,
                ) - timedelta(days=index // 24)
            self.upsert_seed_traffic_count(
                agent=police_test,
                started_at=started_at,
                zone=f"Toamasina {(index % 5) + 1}",
                duration_minutes=(
                    TrafficDuration.FIVE
                    if index % 3 == 0
                    else TrafficDuration.TEN
                    if index % 3 == 1
                    else TrafficDuration.FIFTEEN
                ),
                tuk_count=10 + index,
                cyclo_count=3 + (index % 12),
                location=Point(
                    49.402 + (index % 10) * 0.001,
                    -18.149 - (index % 10) * 0.001,
                    srid=4326,
                ),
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

        self.seed_workflow_scenarios(
            admin_user=admin_user,
            agent_user=agent_user,
            police_user=police_user,
        )

        self.stdout.write(self.style.SUCCESS("Données Mobi501 créées ou mises à jour."))
        self.stdout.write("Compte police : demo-police@mobi501.test")
        self.stdout.write("Compte agent : demo-agent@mobi501.test")
        self.stdout.write(f"Véhicule : {vehicle.registration_number} ({vehicle.pk})")
        self.stdout.write(f"Conducteur : {driver.pk}")
        self.stdout.write(f"Affectation : {assignment.pk}")

    def seed_workflow_scenarios(self, *, admin_user, agent_user, police_user):
        today = timezone.localdate()
        now = timezone.now()

        scenario_users = {}
        user_specs = (
            ("owner-active", UserRole.OWNER),
            ("owner-pending", UserRole.OWNER),
            ("owner-rejected", UserRole.OWNER),
            ("owner-suspended", UserRole.OWNER),
            ("driver-active", UserRole.DRIVER),
            ("driver-qr-revoked", UserRole.DRIVER),
            ("driver-pending", UserRole.DRIVER),
            ("driver-rejected", UserRole.DRIVER),
            ("driver-suspended", UserRole.DRIVER),
        )
        for slug, role in user_specs:
            user, created = User.objects.update_or_create(
                email=f"scenario-{slug}@mobi501.test",
                defaults={
                    "username": f"scenario-{slug}",
                    "role": role,
                    "is_active": True,
                },
            )
            if created:
                user.set_unusable_password()
                user.save(update_fields=["password"])
            scenario_users[slug] = user

        owner_statuses = (
            ("active", Status.ACTIVE),
            ("pending", Status.PENDING),
            ("rejected", Status.REJECTED),
            ("suspended", Status.SUSPENDED),
        )
        owners = {}
        for index, (status_slug, status) in enumerate(owner_statuses, start=1):
            user = scenario_users[f"owner-{status_slug}"]
            owners[status_slug], _ = Owner.objects.update_or_create(
                user=user,
                defaults={
                    "first_name": "Test",
                    "last_name": f"Propriétaire {status_slug}",
                    "phone": f"+2613200000{index}",
                    "cin": f"SCN-OWNER-{index:02d}",
                    "address": "Toamasina — données fictives",
                    "status": status,
                },
            )

        driver_statuses = (
            ("active", Status.ACTIVE),
            ("qr-revoked", Status.ACTIVE),
            ("pending", Status.PENDING),
            ("rejected", Status.REJECTED),
            ("suspended", Status.SUSPENDED),
        )
        drivers = {}
        for index, (status_slug, status) in enumerate(driver_statuses, start=1):
            user = scenario_users[f"driver-{status_slug}"]
            drivers[status_slug], _ = Driver.objects.update_or_create(
                user=user,
                defaults={
                    "first_name": "Test",
                    "last_name": f"Chauffeur {status_slug}",
                    "phone": f"+2613300000{index}",
                    "cin": f"SCN-DRIVER-{index:02d}",
                    "address": "Toamasina — données fictives",
                    "status": status,
                },
            )

        vehicle_specs = (
            ("active-tuktuk", VehicleType.TUK_TUK, Status.ACTIVE),
            ("active-pousse", VehicleType.CYCLO_POUSSE, Status.ACTIVE),
            ("pending", VehicleType.TUK_TUK, Status.PENDING),
            ("rejected", VehicleType.CYCLO_POUSSE, Status.REJECTED),
            ("suspended", VehicleType.TUK_TUK, Status.SUSPENDED),
        )
        vehicles = {}
        for slug, vehicle_type, status in vehicle_specs:
            vehicles[slug], _ = Vehicle.objects.update_or_create(
                registration_number=f"SCN-{slug.upper()}",
                defaults={
                    "owner": owners["active"],
                    "type": vehicle_type,
                    "declared_zone": "Toamasina — données fictives",
                    "status": status,
                },
            )

        active_driver = drivers["active"]
        second_driver = drivers["qr-revoked"]
        active_vehicle = vehicles["active-tuktuk"]
        second_vehicle = vehicles["active-pousse"]
        assignment_specs = (
            ("active", active_vehicle, active_driver, now - timedelta(days=10), None),
            (
                "ended",
                second_vehicle,
                second_driver,
                now - timedelta(days=20),
                now - timedelta(days=10),
            ),
        )
        assignments = {}
        for slug, vehicle, driver, starts_at, ends_at in assignment_specs:
            assignment_id = self.stable_uuid(f"assignment-{slug}")
            assignments[slug], _ = Assignment.objects.update_or_create(
                id=assignment_id,
                defaults={
                    "vehicle": vehicle,
                    "driver": driver,
                    "starts_at": starts_at,
                    "ends_at": ends_at,
                    "created_by": agent_user,
                },
            )

        def ensure_qr(*, subject_type, subject_id, subject):
            qr = QRCode.objects.filter(
                subject_type=subject_type,
                revoked_at__isnull=True,
                **{subject: subject_id},
            ).first()
            if qr is None:
                qr = issue_qr(
                    actor=agent_user,
                    subject_type=subject_type,
                    subject_id=subject_id,
                )
            return qr

        ensure_qr(
            subject_type=SubjectType.VEHICLE,
            subject_id=active_vehicle.pk,
            subject="vehicle_id",
        )
        ensure_qr(
            subject_type=SubjectType.VEHICLE,
            subject_id=second_vehicle.pk,
            subject="vehicle_id",
        )
        ensure_qr(
            subject_type=SubjectType.DRIVER,
            subject_id=active_driver.pk,
            subject="driver_id",
        )
        if not QRCode.objects.filter(
            subject_type=SubjectType.DRIVER,
            driver=second_driver,
            revoked_at__isnull=False,
        ).exists():
            qr = ensure_qr(
                subject_type=SubjectType.DRIVER,
                subject_id=second_driver.pk,
                subject="driver_id",
            )
            revoke_qr(
                actor=admin_user,
                qr_id=qr.pk,
                reason="Cas de démonstration : QR révoqué",
            )

        document_specs = (
            ("driver-expired", active_driver, "driver", DocumentType.IDENTITY_CARD, -1, Status.ACTIVE),
            ("driver-due-today", active_driver, "driver", DocumentType.DRIVER_LICENSE, 0, Status.ACTIVE),
            ("driver-due-1", active_driver, "driver", DocumentType.PURPLE_CARD, 1, Status.ACTIVE),
            ("driver-due-7", active_driver, "driver", DocumentType.CAPACITY_CERTIFICATE, 7, Status.ACTIVE),
            ("driver-due-30", active_driver, "driver", DocumentType.PROVISIONAL_LICENSE_1, 30, Status.ACTIVE),
            ("driver-due-31", active_driver, "driver", DocumentType.PROVISIONAL_LICENSE_2, 31, Status.ACTIVE),
            ("driver-due-90", active_driver, "driver", DocumentType.CONFORMITY, 90, Status.ACTIVE),
            ("owner-due-today", owners["active"], "owner", DocumentType.IDENTITY_CARD, 0, Status.ACTIVE),
            ("vehicle-expired", active_vehicle, "vehicle", DocumentType.INSURANCE, -7, Status.ACTIVE),
            ("vehicle-due-7", active_vehicle, "vehicle", DocumentType.REGISTRATION_CARD, 7, Status.ACTIVE),
            ("vehicle-due-30", active_vehicle, "vehicle", DocumentType.INSPECTION, 30, Status.ACTIVE),
            ("vehicle-due-31", active_vehicle, "vehicle", DocumentType.VIGNETTE, 31, Status.ACTIVE),
            ("document-pending", active_driver, "driver", DocumentType.OTHER, 120, Status.PENDING),
            ("document-rejected", active_driver, "driver", DocumentType.OTHER, 150, Status.REJECTED),
            ("document-suspended", active_driver, "driver", DocumentType.OTHER, 180, Status.SUSPENDED),
        )
        scenario_documents = {}
        for slug, target, target_field, document_type, day_offset, status in document_specs:
            document_id = self.stable_uuid(f"document-{slug}")
            scenario_documents[slug], _ = Document.objects.update_or_create(
                id=document_id,
                defaults={
                    target_field: target,
                    "type": document_type,
                    "expires_on": today + timedelta(days=day_offset),
                    "file": f"registry/documents/mobi501-scenario-{slug}.pdf",
                    "file_checksum_sha256": hashlib.sha256(slug.encode()).hexdigest(),
                    "status": status,
                    "uploaded_by": owners["active"].user,
                },
            )

        for index, result in enumerate(
            (
                InspectionResult.COMPLIANT,
                InspectionResult.NON_COMPLIANT,
                InspectionResult.UNKNOWN,
            )
        ):
            vehicle = active_vehicle if index != 2 else second_vehicle
            driver = active_driver if index != 2 else second_driver
            vehicle_qr = QRCode.objects.filter(vehicle=vehicle, revoked_at__isnull=True).first()
            driver_qr = QRCode.objects.filter(driver=driver, revoked_at__isnull=True).first()
            client_id = self.stable_uuid(f"inspection-result-{result.lower()}")
            payload = f"mobi501-scenario-inspection-{result.lower()}"
            Inspection.objects.update_or_create(
                client_id=client_id,
                defaults={
                    "vehicle": vehicle,
                    "driver": driver,
                    "vehicle_qr_id": vehicle_qr.pk if vehicle_qr else None,
                    "driver_qr_id": driver_qr.pk if driver_qr else None,
                    "agent": police_user,
                    "inspected_at": now - timedelta(hours=index + 1),
                    "location": Point(49.402 + index * 0.001, -18.149 - index * 0.001, srid=4326),
                    "result": result,
                    "reason_codes": [] if result == InspectionResult.COMPLIANT else [result],
                    "payload_hash": hashlib.sha256(payload.encode()).hexdigest(),
                },
            )

        for slug, assignment in assignments.items():
            shift_id = self.stable_uuid(f"shift-{slug}")
            Shift.objects.update_or_create(
                id=shift_id,
                defaults={
                    "assignment": assignment,
                    "created_by": assignment.driver.user,
                    "started_at": now - timedelta(days=2),
                    "ended_at": None if slug == "active" else now - timedelta(days=1),
                    "overlap_detected": slug == "ended",
                },
            )

        for index in range(30):
            record_id = self.stable_uuid(f"traffic-count-{index}")
            TrafficCount.objects.update_or_create(
                id=record_id,
                defaults={
                    "agent": police_user,
                    "started_at": now.replace(hour=8 + index % 12, minute=0, second=0, microsecond=0)
                    - timedelta(days=index),
                    "duration_minutes": (
                        TrafficDuration.FIVE
                        if index % 3 == 0
                        else TrafficDuration.TEN
                        if index % 3 == 1
                        else TrafficDuration.FIFTEEN
                    ),
                    "tuk_count": 8 + index * 2,
                    "cyclo_count": 4 + index % 15,
                    "zone": f"Toamasina {(index % 5) + 1}",
                    "location": Point(
                        49.402 + (index % 10) * 0.001,
                        -18.149 - (index % 10) * 0.001,
                        srid=4326,
                    ),
                },
            )

        report_specs = (
            (
                "submitted",
                AuthorityReportStatus.SUBMITTED,
                ReportTargetType.VEHICLE,
                {"vehicle": active_vehicle},
                "",
                None,
                None,
                AuthorityReportAnalysisStatus.PENDING,
                FraudSeverity.NONE,
            ),
            (
                "in-review",
                AuthorityReportStatus.IN_REVIEW,
                ReportTargetType.DRIVER,
                {"driver": active_driver},
                "",
                agent_user,
                None,
                AuthorityReportAnalysisStatus.RUNNING,
                FraudSeverity.MEDIUM,
            ),
            (
                "confirmed",
                AuthorityReportStatus.CONFIRMED,
                ReportTargetType.DOCUMENT,
                {"document": scenario_documents["vehicle-expired"]},
                AuthorityReportDecision.CONFIRM,
                agent_user,
                admin_user,
                AuthorityReportAnalysisStatus.READY,
                FraudSeverity.HIGH,
            ),
            (
                "classified",
                AuthorityReportStatus.CLASSIFIED,
                ReportTargetType.ASSIGNMENT,
                {"assignment": assignments["ended"]},
                AuthorityReportDecision.CLASSIFY,
                agent_user,
                admin_user,
                AuthorityReportAnalysisStatus.UNAVAILABLE,
                FraudSeverity.LOW,
            ),
            (
                "owner-identity",
                AuthorityReportStatus.SUBMITTED,
                ReportTargetType.OWNER,
                {"owner": owners["active"]},
                "",
                None,
                None,
                AuthorityReportAnalysisStatus.FAILED,
                FraudSeverity.CRITICAL,
            ),
            (
                "association-submitted",
                AuthorityReportStatus.SUBMITTED,
                ReportTargetType.ASSIGNMENT,
                {"assignment": assignments["active"]},
                "",
                None,
                None,
                AuthorityReportAnalysisStatus.PENDING,
                FraudSeverity.NONE,
            ),
            (
                "qr-submitted",
                AuthorityReportStatus.SUBMITTED,
                ReportTargetType.VEHICLE,
                {"vehicle": active_vehicle},
                "",
                None,
                None,
                AuthorityReportAnalysisStatus.UNAVAILABLE,
                FraudSeverity.MEDIUM,
            ),
            (
                "falsification-submitted",
                AuthorityReportStatus.SUBMITTED,
                ReportTargetType.DRIVER,
                {"driver": active_driver},
                "",
                None,
                None,
                AuthorityReportAnalysisStatus.FAILED,
                FraudSeverity.HIGH,
            ),
            (
                "duplicate-submitted",
                AuthorityReportStatus.SUBMITTED,
                ReportTargetType.VEHICLE,
                {"vehicle": second_vehicle},
                "",
                None,
                None,
                AuthorityReportAnalysisStatus.UNAVAILABLE,
                FraudSeverity.LOW,
            ),
        )
        reports = {}
        for index, (
            slug,
            status,
            target_type,
            target,
            decision,
            assigned_to,
            decided_by,
            analysis_status,
            severity,
        ) in enumerate(report_specs):
            client_id = self.stable_uuid(f"report-{slug}")
            decided_at = now - timedelta(minutes=10) if decided_by else None
            report, _ = AuthorityReport.objects.update_or_create(
                client_id=client_id,
                defaults={
                    "reporter": police_user,
                    "target_type": target_type,
                    **target,
                    "context_vehicle": active_vehicle,
                    "context_driver": active_driver,
                    "inspection": None,
                    "observed_at": now - timedelta(hours=index + 2),
                    "reason_code": {
                        "submitted": ReportReason.OTHER,
                        "in-review": ReportReason.QR,
                        "confirmed": ReportReason.DOCUMENT,
                        "classified": ReportReason.OTHER,
                        "owner-identity": ReportReason.IDENTITY,
                        "association-submitted": ReportReason.ASSOCIATION,
                        "qr-submitted": ReportReason.QR,
                        "falsification-submitted": ReportReason.FALSIFICATION,
                        "duplicate-submitted": ReportReason.DUPLICATE,
                    }[slug],
                    "description": f"Signalement de démonstration — {slug}.",
                    "location": Point(49.402 + index * 0.001, -18.149, srid=4326),
                    "payload_hash": hashlib.sha256(f"report-{slug}".encode()).hexdigest(),
                    "fraud_analysis_status": analysis_status,
                    "fraud_severity": severity,
                    "fraud_analysis": (
                        {"findings": [{"code": "DEMO", "severity": severity, "title": "Résultat fictif"}]}
                        if analysis_status == AuthorityReportAnalysisStatus.READY
                        else {}
                    ),
                    "status": status,
                    "assigned_to": assigned_to,
                    "decision": decision,
                    "decision_reason": "Décision de démonstration" if decided_by else "",
                    "decided_by": decided_by,
                    "decided_at": decided_at,
                },
            )
            reports[slug] = report
            AuthorityReportAudit.objects.update_or_create(
                report=report,
                action=status,
                actor=decided_by or assigned_to or police_user,
                defaults={"reason": "Historique de démonstration"},
            )

        issued_specs = (
            (
                "CERT-READY",
                IssuedDocumentType.CAPACITY_CERTIFICATE,
                active_driver,
                None,
                IssuedDocumentStatus.ISSUED,
                now - timedelta(days=5),
                now + timedelta(days=90),
                False,
            ),
            (
                "AUTH-PENDING",
                IssuedDocumentType.OPERATING_AUTHORIZATION,
                None,
                active_vehicle,
                IssuedDocumentStatus.PENDING_GENERATION,
                None,
                None,
                False,
            ),
            (
                "AUTH-FAILED",
                IssuedDocumentType.OPERATING_AUTHORIZATION,
                None,
                second_vehicle,
                IssuedDocumentStatus.GENERATION_FAILED,
                None,
                None,
                False,
            ),
            (
                "CERT-EXPIRED",
                IssuedDocumentType.CAPACITY_CERTIFICATE,
                second_driver,
                None,
                IssuedDocumentStatus.ISSUED,
                now - timedelta(days=60),
                now - timedelta(days=1),
                False,
            ),
            (
                "AUTH-REVOKED",
                IssuedDocumentType.OPERATING_AUTHORIZATION,
                None,
                active_vehicle,
                IssuedDocumentStatus.REVOKED,
                now - timedelta(days=10),
                now + timedelta(days=80),
                True,
            ),
        )
        for suffix, document_type, driver, vehicle, status, issued_at, expires_at, revoked in issued_specs:
            reference = f"SCN-{suffix}"
            payload_hash = hashlib.sha256(reference.encode()).hexdigest()
            issued, _ = IssuedDocument.objects.update_or_create(
                reference_number=reference,
                defaults={
                    "document_type": document_type,
                    "driver": driver,
                    "vehicle": vehicle,
                    "beneficiary": driver.user if driver else vehicle.owner.user,
                    "approved_by": agent_user,
                    "approved_at": now - timedelta(days=10),
                    "issued_at": issued_at,
                    "expires_at": expires_at,
                    "status": status,
                    "template_version": "scenario-v1",
                    "snapshot": {"is_demo": True, "scenario": suffix},
                    "checksum_sha256": payload_hash,
                    "idempotency_key_hash": hashlib.sha256(f"scenario-{suffix}".encode()).hexdigest(),
                    "payload_hash": payload_hash,
                    "is_demo": True,
                    "generation_attempts": 3 if status == IssuedDocumentStatus.GENERATION_FAILED else 1,
                    "generation_error_code": "DEMO_GENERATION_ERROR"
                    if status == IssuedDocumentStatus.GENERATION_FAILED
                    else "",
                    "revoked_at": now if revoked else None,
                    "revoked_by": admin_user if revoked else None,
                    "revocation_reason": "Révocation de démonstration" if revoked else "",
                },
            )
            IssuedDocumentAudit.objects.update_or_create(
                issued_document=issued,
                action=IssuedDocumentAction.REVOKED if revoked else IssuedDocumentAction.APPROVED,
                actor=admin_user if revoked else agent_user,
                defaults={"reason": "Scénario de démonstration"},
            )

        for agent_index, agent in enumerate(AgentName):
            for status_index, run_status in enumerate(AgentRunStatus):
                run_id = self.stable_uuid(f"agent-run-{agent.value}-{run_status.value}")
                AgentRun.objects.update_or_create(
                    id=run_id,
                    defaults={
                        "user": admin_user,
                        "agent": agent,
                        "status": run_status,
                        "answer": (
                            f"Réponse fictive pour {agent.label}."
                            if run_status == AgentRunStatus.SUCCEEDED
                            else None
                        ),
                        "sources": [],
                        "limitations": ["Données de démonstration fictives"],
                        "request_data": {
                            "scenario": f"agent-{agent_index}-{status_index}",
                            "prompt": "Exemple hors ligne",
                        },
                        "failure_code": "DEMO_FAILURE"
                        if run_status == AgentRunStatus.FAILED
                        else "",
                    },
                )

        for index, notification_type in enumerate(NotificationType):
            Notification.objects.update_or_create(
                recipient=admin_user,
                deduplication_key=f"mobi501-scenario-{notification_type.value.lower()}",
                defaults={
                    "type": notification_type,
                    "message": f"Notification fictive — {notification_type.label}.",
                    "reference_id": self.stable_uuid(f"notification-ref-{notification_type.value}"),
                    "read_at": now if index % 2 else None,
                },
            )

    def upsert_seed_document(
        self,
        *,
        target,
        target_field,
        document_type,
        expires_on,
        file_name,
        status,
        uploaded_by,
    ):
        lookup = {
            target_field: target,
            "type": document_type,
            "file": file_name,
        }
        defaults = {
            "expires_on": expires_on,
            "file_checksum_sha256": hashlib.sha256(file_name.encode()).hexdigest(),
            "status": status,
            "uploaded_by": uploaded_by,
        }
        document = Document.objects.filter(**lookup).first()
        if document is None:
            return Document.objects.create(
                id=self.stable_uuid(
                    f"document-{target_field}-{target.pk}-{document_type.value}-{file_name}"
                ),
                **lookup,
                **defaults,
            )
        for field, value in defaults.items():
            setattr(document, field, value)
        document.save()
        return document

    def upsert_seed_assignment(
        self,
        *,
        vehicle,
        driver,
        created_by,
        starts_at,
        ends_at,
        seed_key,
        exclude_ids=(),
    ):
        assignments = Assignment.objects.filter(
            vehicle=vehicle,
            driver=driver,
            created_by=created_by,
            ends_at__isnull=ends_at is None,
        )
        if exclude_ids:
            assignments = assignments.exclude(pk__in=exclude_ids)
        assignment = assignments.order_by("created_at", "id").first()
        if assignment is None:
            return Assignment.objects.create(
                id=self.stable_uuid(f"assignment-{seed_key}"),
                vehicle=vehicle,
                driver=driver,
                created_by=created_by,
                starts_at=starts_at,
                ends_at=ends_at,
            )
        assignment.starts_at = starts_at
        assignment.ends_at = ends_at
        assignment.save(update_fields=["starts_at", "ends_at", "updated_at"])
        return assignment

    def upsert_seed_shift(
        self,
        *,
        assignment,
        started_at,
        created_by,
        ended_at,
        overlap_detected,
    ):
        shift = Shift.objects.filter(
            assignment=assignment,
            created_by=created_by,
        ).order_by("created_at", "id").first()
        defaults = {
            "started_at": started_at,
            "ended_at": ended_at,
            "overlap_detected": overlap_detected,
        }
        if shift is None:
            return Shift.objects.create(
                id=self.stable_uuid(f"shift-base-{assignment.pk}-{created_by.pk}"),
                assignment=assignment,
                created_by=created_by,
                **defaults,
            )
        for field, value in defaults.items():
            setattr(shift, field, value)
        shift.save(update_fields=[*defaults, "created_at"])
        return shift

    def upsert_seed_traffic_count(
        self,
        *,
        agent,
        started_at,
        zone,
        duration_minutes,
        tuk_count,
        cyclo_count,
        location,
    ):
        count = TrafficCount.objects.filter(agent=agent, zone=zone).order_by("created_at", "id").first()
        defaults = {
            "started_at": started_at,
            "duration_minutes": duration_minutes,
            "tuk_count": tuk_count,
            "cyclo_count": cyclo_count,
            "location": location,
        }
        if count is None:
            return TrafficCount.objects.create(
                id=self.stable_uuid(f"traffic-base-{agent.pk}-{zone}"),
                agent=agent,
                zone=zone,
                **defaults,
            )
        for field, value in defaults.items():
            setattr(count, field, value)
        count.save()
        return count

    @staticmethod
    def stable_uuid(value):
        return uuid.uuid5(uuid.NAMESPACE_URL, f"https://mobi501.test/seed/{value}")
