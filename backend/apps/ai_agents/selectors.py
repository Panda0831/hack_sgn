from uuid import UUID

from apps.ai_agents.models import AgentRun
from apps.control.models import Inspection
from apps.mobility.models import Shift
from apps.registry.models import Assignment, Document, Driver, Status, Vehicle
from apps.registry.selectors import drivers_for, vehicles_for
from apps.registry.services import find_duplicate_records


def active_vehicles_for(actor):
    return (
        vehicles_for(actor)
        .filter(status=Status.ACTIVE)
        .prefetch_related("documents")
        .order_by("id")
    )


def runs_for(*, author):
    return AgentRun.objects.filter(user=author).order_by("-created_at", "id")


def run_for(*, author, run_id):
    return runs_for(author=author).filter(pk=run_id).first()


def document_for_review(document_id):
    return (
        Document.objects.select_related("vehicle", "driver")
        .prefetch_related("vehicle__documents")
        .filter(pk=document_id)
        .first()
    )


def dossier_for_review(*, actor, entity_type, entity_id):
    if entity_type == "DRIVER":
        return (
            drivers_for(actor)
            .prefetch_related("documents", "assignments__vehicle__documents")
            .filter(pk=entity_id)
            .first()
        )
    if entity_type == "VEHICLE":
        return (
            vehicles_for(actor)
            .prefetch_related("assignments__driver__documents")
            .filter(pk=entity_id)
            .first()
        )
    return None


def record_evidence_for(reference_id):
    reference_id = UUID(str(reference_id))
    duplicate_groups = find_duplicate_records()
    matches = [
        {
            "entity_type": group["entity_type"],
            "records": len(group["ids"]),
        }
        for groups in duplicate_groups.values()
        for group in groups
        if str(reference_id) in group["ids"]
    ]
    exists = any(
        model.objects.filter(pk=reference_id).exists()
        for model in (Vehicle, Driver, Document, Assignment, Shift, Inspection)
    )
    return {
        "reference_exists": exists,
        "suspected_duplicate_groups": matches,
        "suspected": bool(matches),
    }
