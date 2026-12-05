import json
import logging
from datetime import date

from django.contrib.gis.geos import Point
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import NotFound

from apps.ai_agents import selectors
from apps.ai_agents.models import AgentName, AgentRun, AgentRunStatus
from apps.ai_agents.provider import (
    AIServiceError,
    InvalidAgentResponse,
    generate_answer,
)
from apps.ai_agents.serializers import ModelAnswerSerializer
from apps.ai_agents.tools import execute_tool
from apps.analytics import mobility_pulse as mobility_pulse_service
from apps.analytics import services as analytics_services
from apps.core.errors import DependencyUnavailable
from apps.registry.models import Status, VehicleType
from apps.registry.services import (
    get_driver_document_compliance_reasons,
    get_driver_required_document_types,
    get_vehicle_compliance_reasons,
    get_vehicle_document_compliance_reasons,
    get_vehicle_required_document_types,
)

logger = logging.getLogger(__name__)

ASSISTANT_TOOLS = (
    "get_vehicle_statistics",
    "get_document_expiry_summary",
    "get_anomaly_summary",
    "get_traffic_summary",
    "simulate_quota",
    "get_document_status",
    "get_reference_evidence",
)

AGENT_INSTRUCTIONS = {
    AgentName.ASSISTANT: (
        "MobiAssistant répond aux questions municipales avec les outils "
        "agrégés autorisés. N'affirme que ce que les sources vérifiées établissent."
    ),
    AgentName.VERIFY: (
        "MobiVerify examine le dossier administratif fourni : pièces obligatoires "
        "manquantes, en attente, rejetées ou expirées, échéances et incohérences "
        "établies par les métadonnées. Considère is_compliant et compliance_reasons "
        "comme les résultats déterministes de référence ; ne déduis pas un verdict "
        "différent des seules listes de documents. Explique les motifs et propose "
        "les démarches de régularisation adaptées aux constats. Distingue les faits "
        "des conseils. "
        "N'approuve, ne rejette et ne modifie jamais un dossier ; la décision reste "
        "humaine. Ne prétends pas avoir lu les fichiers."
    ),
    AgentName.FRAUD: (
        "MobiFraud examine les seuls signaux déterministes fournis : pièces "
        "administratives, identité, immatriculation, association, réutilisation "
        "exacte de fichiers, contrôles QR géographiquement incompatibles et "
        "chevauchements Smart Relève. Distingue toujours la non-conformité "
        "administrative d'une suspicion de fraude. Explique les faits, leur "
        "limite et les vérifications humaines utiles. Ne qualifie jamais une "
        "personne de fraudeuse et ne recommande aucune sanction automatique."
    ),
    AgentName.PULSE: (
        "MobiPulse interprète uniquement les contrôles policiers enregistrés et "
        "leurs agrégats. Les zones reflètent les libellés déclarés, les pics sont "
        "des pics d'activité des contrôles et non du trafic total. N'invente aucun "
        "axe routier ni chiffre et ne calcule ni extrapolation ni saturation."
    ),
    AgentName.ADVISOR: (
        "MobiAdvisor explique un scénario arithmétique déterministe à la lumière "
        "des contrôles observés fournis, s'ils existent. Les contrôles ne mesurent "
        "pas seuls le trafic ou un quota optimal. N'émet aucune recommandation "
        "automatique et ne modifie aucune donnée."
    ),
}

BASE_LIMITATIONS = ["Réponse générée par IA, à vérifier."]
AGENT_LIMITATIONS = {
    AgentName.ASSISTANT: ["Données limitées aux outils métier autorisés."],
    AgentName.VERIFY: [
        "Analyse indicative fondée sur les métadonnées du registre ; aucun fichier n'a été lu."
    ],
    AgentName.FRAUD: [
        "Un indice ou un doublon suspecté ne constitue pas un constat de fraude.",
        "La détection QR utilise un seuil indicatif de 5 minutes et 1 km ; elle "
        "ne prouve pas une copie.",
        "Les fichiers administratifs ne sont comparés que par empreinte exacte ; "
        "les anciens fichiers sans empreinte et les copies modifiées peuvent manquer.",
    ],
    AgentName.PULSE: [
        "Contrôles policiers observés uniquement ; aucune extrapolation n'est calculée."
    ],
    AgentName.ADVISOR: [
        "Scénario arithmétique ; aucune recommandation automatique."
    ],
}


def _append_source_data(*, name, arguments, actor):
    data, source = execute_tool(name=name, arguments=arguments, actor=actor)
    return data, [source]


def _active_assignments(queryset, *, now):
    return queryset.filter(starts_at__lte=now).filter(
        Q(ends_at__isnull=True) | Q(ends_at__gt=now)
    )


def _document_metadata(document, *, today):
    return {
        "type": document.type,
        "status": document.status,
        "expires_on": document.expires_on.isoformat(),
        "expired": document.expires_on < today,
    }


def _dossier_data(*, actor, entity_type, entity_id):
    entity = selectors.dossier_for_review(
        actor=actor,
        entity_type=entity_type,
        entity_id=entity_id,
    )
    if entity is None:
        raise NotFound()

    now = timezone.now()
    today = timezone.localdate()
    if entity_type == "DRIVER":
        assignments = list(
            _active_assignments(entity.assignments.select_related("vehicle"), now=now)
        )
        requires_capacity = any(
            assignment.vehicle.type == VehicleType.TUK_TUK for assignment in assignments
        )
        vehicle_type = VehicleType.TUK_TUK if requires_capacity else None
        document_reasons = get_driver_document_compliance_reasons(
            entity,
            for_vehicle_type=vehicle_type,
            at=today,
        )
        is_compliant = entity.status == Status.ACTIVE and not document_reasons
        data = {
            "entity": {
                "type": entity_type,
                "status": entity.status,
                "is_compliant": is_compliant,
                "compliance_reasons": (
                    ([] if entity.status == Status.ACTIVE else ["DRIVER_INACTIVE"])
                    + document_reasons
                ),
                "required_document_types": list(
                    get_driver_required_document_types(for_vehicle_type=vehicle_type)
                ),
                "documents": [
                    _document_metadata(document, today=today)
                    for document in entity.documents.all()
                ],
            },
            "active_assignments": [
                {
                    "vehicle_type": assignment.vehicle.type,
                    "vehicle_status": assignment.vehicle.status,
                    "vehicle_compliance_reasons": get_vehicle_compliance_reasons(
                        assignment.vehicle,
                        at=today,
                    ),
                }
                for assignment in assignments
            ],
        }
    else:
        assignments = list(
            _active_assignments(entity.assignments.select_related("driver"), now=now)
        )
        document_reasons = get_vehicle_document_compliance_reasons(
            entity,
            at=today,
        )
        data = {
            "entity": {
                "type": entity_type,
                "vehicle_type": entity.type,
                "status": entity.status,
                "is_compliant": entity.status == Status.ACTIVE and not document_reasons,
                "compliance_reasons": (
                    ([] if entity.status == Status.ACTIVE else ["VEHICLE_INACTIVE"])
                    + document_reasons
                ),
                "required_document_types": list(
                    get_vehicle_required_document_types(entity)
                ),
                "documents": [
                    _document_metadata(document, today=today)
                    for document in entity.documents.all()
                ],
            },
            "active_assignments": [
                {
                    "driver_status": assignment.driver.status,
                    "driver_compliance_reasons": get_driver_document_compliance_reasons(
                        assignment.driver,
                        for_vehicle_type=entity.type,
                        at=today,
                    )
                    + (
                        []
                        if assignment.driver.status == Status.ACTIVE
                        else ["DRIVER_INACTIVE"]
                    ),
                }
                for assignment in assignments
            ],
        }
    return data


def _period_dates(payload):
    start = payload.get("from")
    end = payload.get("to")
    if isinstance(start, str):
        start = date.fromisoformat(start)
    if isinstance(end, str):
        end = date.fromisoformat(end)
    return start, end


def _report_context(*, actor, payload):
    from_date, to_date = _period_dates(payload)
    overview = analytics_services.get_overview(
        actor=actor,
        from_date=from_date,
        to_date=to_date,
    )
    traffic = analytics_services.get_traffic_summary(
        from_date=from_date,
        to_date=to_date,
    )
    anomalies = analytics_services.get_anomalies(
        from_date=from_date,
        to_date=to_date,
    )
    anomaly_counts = {}
    for anomaly in anomalies:
        anomaly_counts[anomaly["type"]] = anomaly_counts.get(anomaly["type"], 0) + 1
    data = {
        "period": {"from": from_date.isoformat(), "to": to_date.isoformat()},
        "overview": {
            key: overview[key]
            for key in (
                "active_vehicles",
                "compliant",
                "non_compliant",
                "unknown",
            )
        },
        "traffic": {
            key: traffic[key]
            for key in (
                "observations",
                "legacy_observations",
                "tuk_count",
                "cyclo_count",
                "observed_minutes",
                "traffic_levels",
            )
        },
        "suspected_anomalies": {
            "count": len(anomalies),
            "by_type": anomaly_counts,
        },
    }
    sources = [
        {"tool": "get_vehicle_statistics", "count": overview["active_vehicles"]},
        {"tool": "get_traffic_summary", "count": traffic["observations"]},
        {"tool": "get_anomaly_summary", "count": len(anomalies)},
    ]
    return data, sources


def prepare_agent(*, agent, actor, payload, is_report=False):
    request_data = {}
    if is_report:
        data, sources = _report_context(actor=actor, payload=payload)
        limitations = [
            "Rapport fondé sur les agrégats Analytics de la période demandée."
        ]
        tool_names = ()
        question = payload["question"]
    elif agent == AgentName.ASSISTANT:
        data = {}
        sources = []
        limitations = []
        tool_names = ASSISTANT_TOOLS
        question = payload["question"]
    elif agent == AgentName.VERIFY:
        if "document_id" in payload:
            data, sources = _append_source_data(
                name="get_document_status",
                arguments={"document_id": str(payload["document_id"])},
                actor=actor,
            )
            question = "Évalue les métadonnées et l'état de conformité associés."
        else:
            entity_type = payload["entity_type"]
            data = _dossier_data(
                actor=actor,
                entity_type=entity_type,
                entity_id=payload["entity_id"],
            )
            sources = [
                {
                    "tool": "get_registry_dossier",
                    "entity_type": entity_type,
                    "entity_id": str(payload["entity_id"]),
                    "documents": len(data["entity"]["documents"]),
                    "assignments": len(data["active_assignments"]),
                }
            ]
            question = (
                "Analyse ce dossier avant décision. Identifie les pièces manquantes "
                "ou expirées, les anomalies ou incohérences directement établies, "
                "explique la conformité et propose les étapes concrètes de régularisation."
            )
        limitations = []
        tool_names = ()
    elif agent == AgentName.FRAUD:
        if "reference_id" in payload:
            data, sources = _append_source_data(
                name="get_reference_evidence",
                arguments={"reference_id": str(payload["reference_id"])},
                actor=actor,
            )
            request_data = {"severity": "NONE", "findings": []}
        else:
            from apps.control.services import collect_fraud_evidence

            location = None
            if "longitude" in payload and "latitude" in payload:
                location = Point(
                    payload["longitude"],
                    payload["latitude"],
                    srid=4326,
                )
            evidence = collect_fraud_evidence(
                vehicle_id=payload.get("vehicle_id"),
                driver_id=payload.get("driver_id"),
                vehicle_token=payload.get("vehicle_token"),
                driver_token=payload.get("driver_token"),
                location=location,
                observed_at=payload.get("observed_at"),
            )
            data = {
                key: value
                for key, value in evidence.items()
                if key not in {"vehicle_id", "driver_id"}
            }
            sources = [
                {
                    "tool": "collect_fraud_evidence",
                    "vehicle_id": evidence.get("vehicle_id"),
                    "driver_id": evidence.get("driver_id"),
                    "finding_count": len(evidence["findings"]),
                }
            ]
            request_data = {
                "vehicle_id": evidence.get("vehicle_id"),
                "driver_id": evidence.get("driver_id"),
                "observed_at": (
                    payload.get("observed_at").isoformat()
                    if payload.get("observed_at")
                    else None
                ),
                "severity": evidence["severity"],
                "findings": evidence["findings"],
            }
        limitations = []
        tool_names = ()
        question = (
            "Explique les signaux observés, distingue les faits des suspicions et "
            "propose les vérifications administratives concrètes. Ne conclus jamais "
            "à une fraude établie."
        )
    elif agent == AgentName.PULSE:
        from_date, to_date = _period_dates(payload)
        pulse = mobility_pulse_service.get_mobility_pulse(
            actor=actor,
            from_date=from_date,
            to_date=to_date,
            zone=payload.get("zone"),
            granularity="day",
        )
        data = {
            "period": {"from": from_date.isoformat(), "to": to_date.isoformat()},
            "zone": payload.get("zone"),
            "summary": pulse["summary"],
            "category_distribution": pulse["category_distribution"],
            "hourly_activity": pulse["hourly_activity"],
            "zone_concentration": pulse["zone_concentration"],
            "compliance_by_category": pulse["compliance_by_category"],
            "compliance_trend": pulse["compliance_trend"],
            "limitations": pulse["limitations"],
        }
        sources = [
            {
                "tool": "get_mobility_pulse",
                "count": pulse["summary"]["total_controls"],
                "from": from_date.isoformat(),
                "to": to_date.isoformat(),
            }
        ]
        limitations = [
            *pulse["limitations"],
            "Les résultats dépendent du déploiement des agents de contrôle.",
        ]
        tool_names = ()
        question = (
            "Interprète les nombres de contrôles, leur répartition par catégorie, "
            "zone déclarée et heure ainsi que les résultats de conformité. Indique "
            "la période, le volume, les limites et des observations complémentaires "
            "utiles. Distingue clairement l'activité de contrôle de la circulation."
        )
    elif agent == AgentName.ADVISOR:
        quota_arguments = {"proposed_quota": payload["proposed_quota"]}
        if payload.get("zone") is not None:
            quota_arguments["zone"] = payload["zone"]
        scenario, sources = _append_source_data(
            name="simulate_quota",
            arguments=quota_arguments,
            actor=actor,
        )
        data = scenario
        limitations = list(scenario.get("limitations", []))
        if "from" in payload and "to" in payload:
            pulse = mobility_pulse_service.get_mobility_pulse(
                actor=actor,
                from_date=payload["from"],
                to_date=payload["to"],
                zone=payload.get("zone"),
                granularity="month",
            )
            data = {
                "quota_scenario": scenario,
                "inspection_observations": {
                    "period": pulse["period"],
                    "summary": pulse["summary"],
                    "zone_concentration": pulse["zone_concentration"],
                    "compliance_by_category": pulse["compliance_by_category"],
                },
            }
            sources.append(
                {
                    "tool": "get_mobility_pulse",
                    "count": pulse["summary"]["total_controls"],
                    "from": pulse["period"]["from"],
                    "to": pulse["period"]["to"],
                }
            )
            limitations.extend(pulse["limitations"])
        tool_names = ()
        question = (
            "Explique le scénario arithmétique fourni sans présenter le quota comme "
            "optimal. Si des contrôles sont disponibles, mets-les en contexte en "
            "précisant qu'ils reflètent le déploiement des agents, pas tout le trafic. "
            "Ne propose aucune décision automatique."
        )
    else:
        raise ValueError(f"Unknown AI agent: {agent}")

    return {
        "agent": agent,
        "actor": actor,
        "question": question,
        "instruction": AGENT_INSTRUCTIONS[AgentName.ASSISTANT if is_report else agent],
        "source_data": data,
        "sources": sources,
        "limitations": [
            *BASE_LIMITATIONS,
            *AGENT_LIMITATIONS[AgentName.ASSISTANT if is_report else agent],
            *limitations,
        ],
        "tool_names": tool_names,
        "request_data": request_data,
    }


def generate_output(prepared):
    answer_text, dynamic_sources = generate_answer(
        agent=prepared["agent"],
        prompt={
            "instruction": prepared["instruction"],
            "question": prepared["question"],
        },
        actor=prepared["actor"],
        source_data=prepared["source_data"],
        tool_names=prepared["tool_names"],
    )
    try:
        response_data = json.loads(answer_text)
    except (TypeError, json.JSONDecodeError) as error:
        raise InvalidAgentResponse() from error
    serializer = ModelAnswerSerializer(data=response_data)
    if not serializer.is_valid():
        raise InvalidAgentResponse()

    limitations = list(
        dict.fromkeys(
            [
                *prepared["limitations"],
                *serializer.validated_data["limitations"],
            ]
        )
    )[:8]
    return {
        "answer": serializer.validated_data["answer"],
        "sources": prepared["sources"] + dynamic_sources,
        "limitations": limitations,
    }


def _mark_failed(run, error):
    run.status = AgentRunStatus.FAILED
    run.failure_code = error.failure_code
    run.answer = None
    run.limitations = ["Réponse IA indisponible."]
    run.save(
        update_fields=(
            "status",
            "failure_code",
            "answer",
            "limitations",
            "updated_at",
        )
    )


def run_synchronous_agent(*, actor, agent, payload):
    prepared = prepare_agent(agent=agent, actor=actor, payload=payload)
    run = AgentRun.objects.create(
        user=actor,
        agent=agent,
        status=AgentRunStatus.RUNNING,
        request_data=prepared["request_data"],
    )
    try:
        result = generate_output(prepared)
    except AIServiceError as error:
        _mark_failed(run, error)
        raise DependencyUnavailable() from error

    run.status = AgentRunStatus.SUCCEEDED
    run.answer = result["answer"]
    run.sources = result["sources"]
    run.limitations = result["limitations"]
    run.save(
        update_fields=(
            "status",
            "answer",
            "sources",
            "limitations",
            "updated_at",
        )
    )
    return run


@transaction.atomic
def queue_report(*, actor, payload, task):
    run = AgentRun.objects.create(
        user=actor,
        agent=AgentName.ASSISTANT,
        status=AgentRunStatus.QUEUED,
        request_data={
            "question": payload["question"],
            "from": payload["from"].isoformat(),
            "to": payload["to"].isoformat(),
        },
    )

    def enqueue():
        try:
            task.delay(str(run.pk))
        except Exception as error:
            logger.exception("Could not enqueue AI report %s", run.pk)
            AgentRun.objects.filter(pk=run.pk).update(
                status=AgentRunStatus.FAILED,
                failure_code="CELERY_UNAVAILABLE",
            )
            raise DependencyUnavailable() from error

    transaction.on_commit(enqueue)
    return run


@transaction.atomic
def mark_report_running(run_id):
    run = (
        AgentRun.objects.select_for_update()
        .select_related("user")
        .filter(pk=run_id)
        .first()
    )
    if run is None or run.status != AgentRunStatus.QUEUED:
        return None
    run.status = AgentRunStatus.RUNNING
    run.save(update_fields=("status", "updated_at"))
    return run


@transaction.atomic
def mark_report_queued(run_id):
    AgentRun.objects.filter(
        pk=run_id,
        status=AgentRunStatus.RUNNING,
    ).update(status=AgentRunStatus.QUEUED)


def generate_report_result(run):
    payload = {
        **run.request_data,
        "from": date.fromisoformat(run.request_data["from"]),
        "to": date.fromisoformat(run.request_data["to"]),
    }
    prepared = prepare_agent(
        agent=AgentName.ASSISTANT,
        actor=run.user,
        payload=payload,
        is_report=True,
    )
    return generate_output(prepared)


@transaction.atomic
def mark_report_succeeded(run_id, result):
    run = AgentRun.objects.select_for_update().get(pk=run_id)
    if run.status != AgentRunStatus.RUNNING:
        return run
    run.status = AgentRunStatus.SUCCEEDED
    run.answer = result["answer"]
    run.sources = result["sources"]
    run.limitations = result["limitations"]
    run.failure_code = ""
    run.save(
        update_fields=(
            "status",
            "answer",
            "sources",
            "limitations",
            "failure_code",
            "updated_at",
        )
    )
    from apps.core.events import publish_event

    publish_event(
        "report.ready",
        payload={
            "recipient_id": str(run.user_id),
            "report_id": str(run.pk),
        },
    )
    return run


@transaction.atomic
def mark_report_failed(run_id, *, failure_code):
    run = AgentRun.objects.select_for_update().get(pk=run_id)
    if run.status in (AgentRunStatus.QUEUED, AgentRunStatus.RUNNING):
        run.status = AgentRunStatus.FAILED
        run.failure_code = failure_code
        run.answer = None
        run.limitations = ["Rapport indisponible."]
        run.save(
            update_fields=(
                "status",
                "failure_code",
                "answer",
                "limitations",
                "updated_at",
            )
        )
    return run
