from datetime import UTC, datetime, time, timedelta
from uuid import NAMESPACE_URL, UUID, uuid5

from django.db.models import CharField, Count, F, Q, Value
from django.db.models.functions import Coalesce, NullIf, Trim
from django.utils import timezone

from apps.analytics import selectors
from apps.mobility.models import Shift
from apps.mobility.services import aggregate_traffic_counts, aggregate_traffic_levels
from apps.registry.models import (
    Assignment,
    Document,
    DocumentType,
    Status,
    Vehicle,
    VehicleType,
)
from apps.registry.services import find_duplicate_records, get_compliance_status

OVERVIEW_LIMITATIONS = [
    "Statuts calculés à la date de la requête.",
    "La période filtre la date de création des véhicules, pas un état historique.",
    "La conformité inconnue n'est pas assimilée à conforme.",
    "La zone des véhicules provient du libellé déclaré au registre.",
]
DRIVERS_LIMITATIONS = [
    "Statuts calculés à la date de la requête.",
    "La période filtre la date de création des conducteurs, pas un état historique.",
    "La conformité inconnue n'est pas assimilée à conforme.",
    "La zone des conducteurs provient de la zone déclarée de leurs véhicules affectés.",
]
OBSERVATION_LIMITATIONS = ["Observations partielles."]
SIMULATION_LIMITATIONS = [
    "Scénario arithmétique, pas une recommandation automatique."
]


def _period(from_date, to_date):
    return {"from": from_date, "to": to_date}


def get_overview(*, actor, from_date, to_date, zone=None):
    vehicles = selectors.active_vehicles_for(
        actor=actor,
        from_date=from_date,
        to_date=to_date,
        zone=zone,
    )
    compliant = non_compliant = unknown = 0
    for vehicle in vehicles:
        state = get_compliance_status(vehicle)
        if state is True:
            compliant += 1
        elif state is False:
            non_compliant += 1
        else:
            unknown += 1
    return {
        "period": _period(from_date, to_date),
        "limitations": OVERVIEW_LIMITATIONS,
        "active_vehicles": compliant + non_compliant + unknown,
        "compliant": compliant,
        "non_compliant": non_compliant,
        "unknown": unknown,
    }


def get_heatmap(*, actor, from_date, to_date, source, zone=None):
    locations = {}

    def add_observation(point, *, count, tuk_tuk=0, cyclo_pousse=0, unknown=0):
        # Round to roughly 100 m cells so normal GPS drift does not split a hotspot.
        longitude = round(point.x, 3)
        latitude = round(point.y, 3)
        key = (longitude, latitude)
        totals = locations.setdefault(
            key,
            {"count": 0, "tuk_tuk": 0, "cyclo_pousse": 0, "unknown": 0},
        )
        totals["count"] += count
        totals["tuk_tuk"] += tuk_tuk
        totals["cyclo_pousse"] += cyclo_pousse
        totals["unknown"] += unknown

    if source == "inspections":
        for inspection in selectors.inspections_in_period(
            actor=actor,
            from_date=from_date,
            to_date=to_date,
            zone=zone,
        ):
            vehicle_type = inspection.vehicle.type if inspection.vehicle else None
            add_observation(
                inspection.location,
                count=1,
                tuk_tuk=int(vehicle_type == VehicleType.TUK_TUK),
                cyclo_pousse=int(vehicle_type == VehicleType.CYCLO_POUSSE),
                unknown=int(
                    vehicle_type not in {VehicleType.TUK_TUK, VehicleType.CYCLO_POUSSE}
                ),
            )
        source_limitations = [
            "Une inspection représente un véhicule contrôlé, pas un comptage exhaustif du trafic.",
            "Les positions sont regroupées par cellules GPS d’environ 100 m ; aucun nom de rue n’est déduit.",
        ]
    else:
        for count in selectors.traffic_counts_in_period(
            from_date=from_date,
            to_date=to_date,
            zone=zone,
        ):
            if count.traffic_level:
                add_observation(count.location, count=1, unknown=1)
            else:
                add_observation(
                    count.location,
                    count=count.tuk_count + count.cyclo_count,
                    tuk_tuk=count.tuk_count,
                    cyclo_pousse=count.cyclo_count,
                )
        source_limitations = [
            "Les observations qualitatives valent une observation ; les comptages chiffrés additionnent les deux catégories.",
            "Les positions sont regroupées par cellules GPS d’environ 100 m ; aucun nom de rue n’est déduit.",
        ]

    features = [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [longitude, latitude]},
            "properties": totals,
        }
        for (longitude, latitude), totals in sorted(locations.items())
    ]
    return {
        "period": _period(from_date, to_date),
        "limitations": [*OBSERVATION_LIMITATIONS, *source_limitations],
        "source": source,
        "features": {"type": "FeatureCollection", "features": features},
    }


def get_inspection_frequency(*, actor, from_date, to_date, zone=None):
    rows = (
        selectors.inspection_frequency_rows(
            actor=actor,
            from_date=from_date,
            to_date=to_date,
            zone=zone,
        )
        .annotate(
            registered_zone=Coalesce(
                NullIf(Trim(F("vehicle__declared_zone")), Value("")),
                Value("Zone non renseignée"),
                output_field=CharField(),
            )
        )
        .values("registered_zone")
        .annotate(
            tuk_tuk_count=Count(
                "id",
                filter=Q(vehicle__type=VehicleType.TUK_TUK),
            ),
            cyclo_count=Count(
                "id",
                filter=Q(vehicle__type=VehicleType.CYCLO_POUSSE),
            ),
            unidentified_count=Count(
                "id",
                filter=Q(vehicle__isnull=True),
            ),
            total=Count("id"),
        )
        .order_by("registered_zone")
    )
    return {
        "period": _period(from_date, to_date),
        "limitations": [
            "Chaque contrôle enregistré compte une fois, y compris les contrôles non conformes.",
            "La zone provient du libellé déclaré au dossier du véhicule; le GPS reste disponible sur la carte des contrôles.",
            "Une association chauffeur-véhicule active n'est pas requise pour compter un contrôle.",
        ],
        "zones": [
            {
                "zone": row["registered_zone"],
                "tuk_tuk_count": row["tuk_tuk_count"],
                "cyclo_count": row["cyclo_count"],
                "unidentified_count": row["unidentified_count"],
                "total": row["total"],
            }
            for row in rows
        ],
    }


def _date_in_period(value, from_date, to_date):
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return from_date <= value.astimezone(UTC).date() <= to_date


def _anomaly_id(*, anomaly_type, references):
    refs = ":".join(sorted(str(reference) for reference in references))
    return uuid5(NAMESPACE_URL, f"mobi501:analytics:{anomaly_type}:{refs}")


def _new_anomaly(*, anomaly_type, reference_id, peer_id=None):
    references = (reference_id,) if peer_id is None else (reference_id, peer_id)
    return {
        "id": _anomaly_id(anomaly_type=anomaly_type, references=references),
        "type": anomaly_type,
        "reference_id": UUID(str(reference_id)),
        "status": "SUSPECTED",
    }


def _duplicate_group_anomalies(
    *,
    groups,
    model,
    anomaly_type,
    from_date,
    to_date,
):
    ids = {identifier for group in groups for identifier in group["ids"]}
    timestamps = {
        str(pk): created_at
        for pk, created_at in model.objects.filter(pk__in=ids).values_list(
            "pk", "created_at"
        )
    }
    results = []
    for group in groups:
        members = [
            identifier for identifier in group["ids"] if identifier in timestamps
        ]
        ordered = sorted(
            members,
            key=lambda identifier: (timestamps[identifier], identifier),
        )
        if len(ordered) < 2:
            continue
        canonical = ordered[0]
        for identifier in ordered[1:]:
            if _date_in_period(timestamps[identifier], from_date, to_date):
                results.append(
                    _new_anomaly(
                        anomaly_type=anomaly_type,
                        reference_id=identifier,
                        peer_id=canonical,
                    )
                )
    return results


def _overlapping_assignment_anomalies(groups, *, from_date, to_date):
    ids = {identifier for group in groups for identifier in group["ids"]}
    assignments = {
        str(assignment.pk): assignment
        for assignment in Assignment.objects.filter(pk__in=ids)
    }
    results = []
    for group in groups:
        members = [assignments[identifier] for identifier in group["ids"] if identifier in assignments]
        if len(members) < 2:
            continue
        first, second = sorted(members, key=lambda assignment: (assignment.starts_at, str(assignment.pk)))
        overlap_start = second.starts_at
        overlap_end = min(
            (
                assignment.ends_at
                for assignment in members
                if assignment.ends_at is not None
            ),
            default=None,
        )
        if overlap_end is not None and overlap_start >= overlap_end:
            continue
        if _date_in_period(overlap_start, from_date, to_date):
            results.append(
                _new_anomaly(
                    anomaly_type="OVERLAPPING_ASSIGNMENT",
                    reference_id=second.pk,
                    peer_id=first.pk,
                )
            )
    return results


def get_anomalies(*, from_date, to_date):
    duplicates = find_duplicate_records()
    anomalies = []
    anomalies.extend(
        _duplicate_group_anomalies(
            groups=duplicates["vehicles"],
            model=Vehicle,
            anomaly_type="DUPLICATE_REGISTRATION",
            from_date=from_date,
            to_date=to_date,
        )
    )
    anomalies.extend(
        _duplicate_group_anomalies(
            groups=duplicates["documents"],
            model=Document,
            anomaly_type="DUPLICATE_DOCUMENT",
            from_date=from_date,
            to_date=to_date,
        )
    )
    anomalies.extend(
        _overlapping_assignment_anomalies(
            duplicates["assignments"],
            from_date=from_date,
            to_date=to_date,
        )
    )

    start = datetime.combine(from_date, time.min, tzinfo=UTC)
    until = datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=UTC)
    anomalies.extend(
        _new_anomaly(anomaly_type="OVERLAPPING_SHIFT", reference_id=shift_id)
        for shift_id in Shift.objects.filter(
            overlap_detected=True,
            started_at__gte=start,
            started_at__lt=until,
        ).values_list("id", flat=True)
    )
    return sorted(
        anomalies,
        key=lambda anomaly: (
            anomaly["type"],
            str(anomaly["reference_id"]),
            str(anomaly["id"]),
        ),
    )


def get_traffic_summary(*, from_date, to_date, zone=None):
    start, until = selectors.period_bounds(from_date, to_date)
    filters = {
        "started_from": start,
        "started_before": until,
        "zone": zone,
    }
    totals = aggregate_traffic_counts(
        **filters,
    )
    levels = aggregate_traffic_levels(
        **filters,
    )
    return {
        "period": _period(from_date, to_date),
        "limitations": [
            *OBSERVATION_LIMITATIONS,
            "Les niveaux de trafic sont des observations qualitatives, pas des nombres de véhicules.",
            "Les passages et minutes observées proviennent uniquement des anciens comptages chiffrés.",
            "La position correspond au GPS de l'agent ; les zones déclarées restent facultatives.",
        ],
        "observations": totals["count"] + levels["count"],
        "legacy_observations": totals["count"],
        "tuk_count": totals["tuk_count"],
        "cyclo_count": totals["cyclo_count"],
        "observed_minutes": totals["duration_minutes"],
        "traffic_levels": levels["traffic_levels"],
    }


def simulate_quota(*, actor, proposed_quota, zone=None):
    normalized_zone = zone.strip() if zone else None
    current_active = selectors.active_vehicle_count(actor, zone=normalized_zone)
    limitations = list(SIMULATION_LIMITATIONS)
    if normalized_zone:
        limitations.append(
            "La zone des véhicules provient du libellé déclaré au registre."
        )
    return {
        "zone": normalized_zone,
        "current_active": current_active,
        "proposed_quota": proposed_quota,
        "difference": proposed_quota - current_active,
        "limitations": limitations,
    }


def _driver_compliance_status(driver, *, today):
    documents = list(driver.documents.all())
    if not documents:
        return None
    if driver.status != Status.ACTIVE:
        return False
    active = [doc for doc in documents if doc.status == Status.ACTIVE]
    if any(doc.expires_on < today for doc in active):
        return False
    if not any(doc.type == DocumentType.DRIVER_LICENSE for doc in active):
        return False
    return True


def _driver_has_active_assignment(driver, *, moment, zone=None):
    normalized_zone = zone.strip().lower() if zone else None
    for assignment in driver.assignments.all():
        if assignment.starts_at > moment:
            continue
        if assignment.ends_at is not None and assignment.ends_at < moment:
            continue
        if (
            normalized_zone is not None
            and assignment.vehicle.declared_zone.strip().lower() != normalized_zone
        ):
            continue
        return True
    return False


def get_driver_statistics(*, actor, from_date, to_date, zone=None):
    drivers = selectors.active_drivers_for(
        actor=actor,
        from_date=from_date,
        to_date=to_date,
        zone=zone,
    )
    today = timezone.localdate()
    moment = timezone.now()
    compliant = non_compliant = unknown = assigned_drivers = 0
    for driver in drivers:
        state = _driver_compliance_status(driver, today=today)
        if state is True:
            compliant += 1
        elif state is False:
            non_compliant += 1
        else:
            unknown += 1
        if _driver_has_active_assignment(driver, moment=moment, zone=zone):
            assigned_drivers += 1

    return {
        "period": _period(from_date, to_date),
        "limitations": DRIVERS_LIMITATIONS,
        "active_drivers": compliant + non_compliant + unknown,
        "assigned_drivers": assigned_drivers,
        "compliant": compliant,
        "non_compliant": non_compliant,
        "unknown": unknown,
    }
