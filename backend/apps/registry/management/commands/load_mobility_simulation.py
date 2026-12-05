import csv
import re
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import User, UserRole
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
from apps.registry.services import (
    get_compliance_status,
    get_driver_compliance_status,
    get_driver_required_document_types,
    get_vehicle_required_document_types,
)
from apps.registry.storage import private_storage

DATA_FILE = Path(__file__).resolve().parents[2] / "fixtures" / "mobility_simulation.csv"
SIMULATION_DOCUMENT_ROOT = "registry/simulation/"
EXPECTED_RECORDS = 60
EXPECTED_COMPLIANT_RECORDS = 30
VEHICLE_ISSUES = {
    "NONE": None,
    "MISSING_INSURANCE": DocumentType.INSURANCE,
    "EXPIRED_INSPECTION": DocumentType.INSPECTION,
    "PENDING_VIGNETTE": DocumentType.VIGNETTE,
    "REJECTED_CONFORMITY": DocumentType.CONFORMITY,
    "MISSING_PROVISIONAL_LICENSE_2": DocumentType.PROVISIONAL_LICENSE_2,
}
DRIVER_ISSUES = {"NONE", "EXPIRED_CAPACITY_CERTIFICATE"}
DOCUMENT_LABELS = dict(DocumentType.choices)


def _pdf_string(value):
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return normalized.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _synthetic_pdf(*, plate, person_name, document_type):
    lines = (
        "FICTITIOUS DOCUMENT - SIMULATION ONLY",
        f"Vehicle: {plate}",
        f"Person: {person_name}",
        f"Document: {DOCUMENT_LABELS[document_type]}",
        "Not an official or valid administrative document.",
    )
    commands = ["BT", "/F1 13 Tf", "50 780 Td"]
    for index, line in enumerate(lines):
        if index:
            commands.append("0 -30 Td")
        commands.append(f"({_pdf_string(line)}) Tj")
    commands.append("ET")
    stream = "\n".join(commands).encode("ascii")

    objects = (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
        + stream
        + b"\nendstream",
    )
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode("ascii"))
        pdf.extend(body)
        pdf.extend(b"\nendobj\n")

    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return bytes(pdf)


class Command(BaseCommand):
    help = "Charge 60 dossiers fictifs de mobilité (30 conformes) dans la base courante."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Vérifie le fichier et les conflits sans créer de données.",
        )

    def handle(self, *args, **options):
        rows = self._read_rows()
        self._validate_rows(rows)
        actor = self._municipal_actor()
        self._validate_plate_collisions(rows)
        if options["dry_run"]:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Fichier valide : {len(rows)} dossiers, "
                    f"{EXPECTED_COMPLIANT_RECORDS} conformes attendus."
                )
            )
            return

        today = timezone.localdate()
        valid_until = today + timedelta(days=730)
        expired_on = today - timedelta(days=30)
        assignment_start = timezone.make_aware(
            datetime(2025, 1, 1, 8, 0),
            timezone.get_current_timezone(),
        )
        created_files = []
        stale_files = []

        try:
            with transaction.atomic():
                for row in rows:
                    owner, driver, vehicle = self._upsert_profiles(row)
                    Assignment.objects.update_or_create(
                        vehicle=vehicle,
                        driver=driver,
                        starts_at=assignment_start,
                        defaults={"ends_at": None, "created_by": actor},
                    )

                    desired_documents = self._profile_documents(
                        row,
                        "owner",
                        owner,
                        (DocumentType.IDENTITY_CARD,),
                        valid_until,
                        expired_on,
                    )
                    driver_types = get_driver_required_document_types(
                        for_vehicle_type=vehicle.type
                    )
                    desired_documents.extend(
                        self._profile_documents(
                            row,
                            "driver",
                            driver,
                            driver_types,
                            valid_until,
                            expired_on,
                        )
                    )
                    desired_documents.extend(
                        self._vehicle_documents(row, vehicle, valid_until, expired_on)
                    )
                    self._sync_documents(
                        row,
                        owner,
                        driver,
                        vehicle,
                        desired_documents,
                        actor,
                        created_files,
                        stale_files,
                    )

                vehicles = Vehicle.objects.filter(
                    registration_number__in=[row["registration_number"] for row in rows]
                ).prefetch_related("assignments__driver")
                pairs = []
                for vehicle in vehicles:
                    assignment = (
                        vehicle.assignments.filter(ends_at__isnull=True)
                        .order_by("-starts_at")
                        .first()
                    )
                    if assignment is None:
                        raise CommandError(f"Aucune association de simulation pour {vehicle}.")
                    pairs.append((vehicle, assignment.driver))

                compliant_vehicles = sum(
                    get_compliance_status(vehicle) is True for vehicle, _ in pairs
                )
                compliant_pairs = sum(
                    get_compliance_status(vehicle) is True
                    and get_driver_compliance_status(driver, for_vehicle_type=vehicle.type) is True
                    for vehicle, driver in pairs
                )
                if (
                    len(pairs) != EXPECTED_RECORDS
                    or compliant_vehicles != EXPECTED_COMPLIANT_RECORDS
                    or compliant_pairs != EXPECTED_COMPLIANT_RECORDS
                ):
                    raise CommandError(
                        "Le jeu importé ne produit pas le résultat attendu "
                        f"(véhicules conformes={compliant_vehicles}, "
                        f"dossiers entièrement conformes={compliant_pairs})."
                    )
        except Exception:
            for path in created_files:
                private_storage.delete(path)
            raise

        for path in stale_files:
            private_storage.delete(path)

        documents_count = Document.objects.filter(
            file__startswith=SIMULATION_DOCUMENT_ROOT,
        ).filter(
            Q(vehicle__registration_number__in=[row["registration_number"] for row in rows])
            | Q(owner__cin__startswith="SIM-OWNER-")
            | Q(driver__cin__startswith="SIM-DRIVER-")
        ).count()
        self.stdout.write(
            self.style.SUCCESS(
                f"Chargés : {EXPECTED_RECORDS} véhicules, "
                f"{EXPECTED_RECORDS} propriétaires, {EXPECTED_RECORDS} chauffeurs, "
                f"{documents_count} justificatifs fictifs. "
                f"Conformes : {compliant_vehicles}/{EXPECTED_RECORDS}."
            )
        )

    def _read_rows(self):
        try:
            with DATA_FILE.open(encoding="utf-8", newline="") as file:
                return list(csv.DictReader(file))
        except OSError as exc:
            raise CommandError(f"Fichier de simulation introuvable : {DATA_FILE}") from exc

    def _validate_rows(self, rows):
        if len(rows) != EXPECTED_RECORDS:
            raise CommandError(
                f"Le fichier doit contenir exactement {EXPECTED_RECORDS} dossiers."
            )

        ids = set()
        plates = set()
        fully_compliant = 0
        for row in rows:
            row_id = row["id"]
            plate = row["registration_number"]
            vehicle_type = row["vehicle_type"]
            vehicle_issue = row["vehicle_issue"]
            driver_issue = row["driver_issue"]
            if row_id in ids or not re.fullmatch(r"\d+", row_id):
                raise CommandError(f"Identifiant de dossier dupliqué ou invalide : {row_id}")
            if plate in plates or not re.fullmatch(r"TMM-\d{4}", plate):
                raise CommandError(f"Matricule dupliqué ou invalide : {plate}")
            if vehicle_type not in VehicleType.values:
                raise CommandError(f"Type de véhicule invalide dans {plate}.")
            if vehicle_issue not in VEHICLE_ISSUES or driver_issue not in DRIVER_ISSUES:
                raise CommandError(f"Situation de conformité invalide dans {plate}.")
            if vehicle_issue == "PENDING_VIGNETTE" and vehicle_type != VehicleType.CYCLO_POUSSE:
                raise CommandError(f"La vignette concerne un cyclo-pousse ({plate}).")
            if vehicle_issue != "NONE" and vehicle_issue != "PENDING_VIGNETTE":
                if vehicle_type != VehicleType.TUK_TUK:
                    raise CommandError(f"Le document déclaré n'est pas requis pour {plate}.")
            if driver_issue == "EXPIRED_CAPACITY_CERTIFICATE" and vehicle_type != VehicleType.TUK_TUK:
                raise CommandError(f"Le certificat de capacité concerne un tuk-tuk ({plate}).")
            if not all(
                row[field].strip()
                for field in (
                    "owner_first_name",
                    "owner_last_name",
                    "owner_phone",
                    "driver_first_name",
                    "driver_last_name",
                    "driver_phone",
                    "declared_zone",
                )
            ):
                raise CommandError(f"Informations de profil manquantes dans {plate}.")
            ids.add(row_id)
            plates.add(plate)
            fully_compliant += vehicle_issue == "NONE" and driver_issue == "NONE"

        if fully_compliant != EXPECTED_COMPLIANT_RECORDS:
            raise CommandError(
                f"Le fichier doit contenir exactement {EXPECTED_COMPLIANT_RECORDS} "
                "dossiers entièrement conformes."
            )

    def _municipal_actor(self):
        actor = User.objects.filter(
            role=UserRole.MUNICIPAL_AGENT,
            is_active=True,
        ).first()
        if actor is None:
            actor = User.objects.filter(role=UserRole.ADMIN, is_active=True).first()
        if actor is None:
            raise CommandError(
                "Aucun compte municipal actif : créez un agent municipal ou un administrateur."
            )
        return actor

    def _validate_plate_collisions(self, rows):
        for row in rows:
            existing = Vehicle.objects.filter(
                registration_number__iexact=row["registration_number"]
            ).select_related("owner").first()
            expected_cin = f"SIM-OWNER-{int(row['id']):04d}"
            if existing and existing.owner.cin != expected_cin:
                raise CommandError(
                    f"Le matricule {row['registration_number']} existe déjà "
                    "et ne fait pas partie du jeu de simulation."
                )

    def _upsert_profiles(self, row):
        suffix = int(row["id"])
        owner_cin = f"SIM-OWNER-{suffix:04d}"
        driver_cin = f"SIM-DRIVER-{suffix:04d}"
        if Owner.objects.filter(cin__iexact=owner_cin).exclude(user__isnull=True).exists():
            raise CommandError(f"Le CIN fictif {owner_cin} est associé à un compte.")
        if Driver.objects.filter(cin__iexact=driver_cin).exclude(user__isnull=True).exists():
            raise CommandError(f"Le CIN fictif {driver_cin} est associé à un compte.")

        owner, _ = Owner.objects.update_or_create(
            cin=owner_cin,
            defaults={
                "user": None,
                "first_name": row["owner_first_name"],
                "last_name": row["owner_last_name"],
                "phone": row["owner_phone"],
                "address": f"Adresse de simulation, {row['declared_zone']}, Toamasina",
                "status": Status.ACTIVE,
            },
        )
        driver, _ = Driver.objects.update_or_create(
            cin=driver_cin,
            defaults={
                "user": None,
                "first_name": row["driver_first_name"],
                "last_name": row["driver_last_name"],
                "phone": row["driver_phone"],
                "address": f"Adresse de simulation, {row['declared_zone']}, Toamasina",
                "status": Status.ACTIVE,
            },
        )
        vehicle, _ = Vehicle.objects.update_or_create(
            registration_number=row["registration_number"],
            defaults={
                "owner": owner,
                "type": row["vehicle_type"],
                "declared_zone": row["declared_zone"],
                "status": Status.ACTIVE,
            },
        )
        return owner, driver, vehicle

    def _profile_documents(self, row, target_kind, target, document_types, valid_until, expired_on):
        issue = row["driver_issue"] if target_kind == "driver" else "NONE"
        result = []
        for document_type in document_types:
            status = Status.ACTIVE
            expires_on = valid_until
            if (
                target_kind == "driver"
                and issue == "EXPIRED_CAPACITY_CERTIFICATE"
                and document_type == DocumentType.CAPACITY_CERTIFICATE
            ):
                expires_on = expired_on
            result.append((target_kind, target, document_type, status, expires_on))
        return result

    def _vehicle_documents(self, row, vehicle, valid_until, expired_on):
        issue = row["vehicle_issue"]
        missing_type = VEHICLE_ISSUES[issue]
        result = []
        for document_type in get_vehicle_required_document_types(vehicle):
            if issue.startswith("MISSING_") and document_type == missing_type:
                continue
            status = Status.ACTIVE
            expires_on = valid_until
            if issue == "EXPIRED_INSPECTION" and document_type == DocumentType.INSPECTION:
                expires_on = expired_on
            elif issue == "PENDING_VIGNETTE" and document_type == DocumentType.VIGNETTE:
                status = Status.PENDING
            elif issue == "REJECTED_CONFORMITY" and document_type == DocumentType.CONFORMITY:
                status = Status.REJECTED
            result.append(("vehicle", vehicle, document_type, status, expires_on))
        return result

    def _sync_documents(
        self,
        row,
        owner,
        driver,
        vehicle,
        desired_documents,
        actor,
        created_files,
        stale_files,
    ):
        targets = {"owner": owner, "driver": driver, "vehicle": vehicle}
        desired_paths = set()
        for target_kind, target, document_type, status, expires_on in desired_documents:
            plate = row["registration_number"]
            path = (
                f"{SIMULATION_DOCUMENT_ROOT}{plate}/"
                f"{target_kind}-{document_type.lower()}.pdf"
            )
            if not private_storage.exists(path):
                content = _synthetic_pdf(
                    plate=plate,
                    person_name=(
                        f"{row[f'{target_kind}_first_name']} "
                        f"{row[f'{target_kind}_last_name']}"
                        if target_kind in ("owner", "driver")
                        else f"{row['owner_first_name']} {row['owner_last_name']}"
                    ),
                    document_type=document_type,
                )
                path = private_storage.save(path, ContentFile(content))
                created_files.append(path)
            desired_paths.add(path)

            lookup = {
                target_kind: target,
                "type": document_type,
                "file": path,
            }
            document = Document.objects.filter(**lookup).first()
            if document is None:
                document = Document(**lookup)
            document.status = status
            document.expires_on = expires_on
            document.uploaded_by = actor
            document.save()

        for target_kind, target in targets.items():
            old_documents = Document.objects.filter(
                **{target_kind: target},
                file__startswith=SIMULATION_DOCUMENT_ROOT,
            )
            for document in old_documents:
                if document.file.name not in desired_paths:
                    stale_files.append(document.file.name)
                    document.delete()
