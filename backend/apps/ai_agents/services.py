import json
import logging
from datetime import date

from django.db import transaction

from apps.ai_agents.models import AgentName, AgentRun, AgentRunStatus
from apps.ai_agents.provider import (
    AIServiceError,
    InvalidAgentResponse,
    generate_answer,
)
from apps.ai_agents.serializers import ModelAnswerSerializer
from apps.ai_agents.tools import execute_tool
from apps.analytics import services as analytics_services
from apps.core.errors import DependencyUnavailable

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
        "MobiVerify explique les métadonnées et échéances du document fourni. "
        "Il ne lit pas le fichier et ne remplace jamais une validation humaine."
    ),
    AgentName.FRAUD: (
        "MobiFraud décrit les doublons détectés comme des indices à vérifier, "
        "jamais comme une fraude établie."
    ),
    AgentName.PULSE: (
        "MobiPulse décrit uniquement les comptages observés et leur période. "
        "Il ne calcule ni extrapolation ni saturation certaine."
    ),
    AgentName.ADVISOR: (
        "MobiAdvisor explique un scénario arithmétique déterministe, sans "
        "recommandation automatique ni mutation."
    ),
}

BASE_LIMITATIONS = ["Réponse générée par IA, à vérifier."]
AGENT_LIMITATIONS = {
    AgentName.ASSISTANT: ["Données limitées aux outils métier autorisés."],
    AgentName.VERIFY: [
        "Métadonnées du registre uniquement ; aucun fichier n'a été lu."
    ],
    AgentName.FRAUD: [
        "Un doublon suspecté ne constitue pas un constat de fraude."
    ],
    AgentName.PULSE: [
        "Comptages observés uniquement ; aucune extrapolation n'est calculée."
    ],
    AgentName.ADVISOR: [
        "Scénario arithmétique ; aucune recommandation automatique."
    ],
}


def _append_source_data(*, name, arguments, actor):
    data, source = execute_tool(name=name, arguments=arguments, actor=actor)
    return data, [source]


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
        data, sources = _append_source_data(
            name="get_document_status",
            arguments={"document_id": str(payload["document_id"])},
            actor=actor,
        )
        limitations = []
        tool_names = ()
        question = "Évalue les métadonnées et l'état de conformité associés."
    elif agent == AgentName.FRAUD:
        data, sources = _append_source_data(
            name="get_reference_evidence",
            arguments={"reference_id": str(payload["reference_id"])},
            actor=actor,
        )
        limitations = []
        tool_names = ()
        question = "Explique les indices vérifiables concernant cette référence."
    elif agent == AgentName.PULSE:
        from_date, to_date = _period_dates(payload)
        traffic_arguments = {
            "from_date": payload["from"],
            "to_date": payload["to"],
        }
        if payload.get("zone") is not None:
            traffic_arguments["zone"] = payload["zone"]
        traffic, traffic_sources = _append_source_data(
            name="get_traffic_summary",
            arguments=traffic_arguments,
            actor=actor,
        )
        overview = analytics_services.get_overview(
            actor=actor,
            from_date=from_date,
            to_date=to_date,
            zone=payload.get("zone"),
        )
        drivers = analytics_services.get_driver_statistics(
            actor=actor,
            from_date=from_date,
            to_date=to_date,
            zone=payload.get("zone"),
        )
        heatmap = analytics_services.get_heatmap(
            actor=actor,
            from_date=from_date,
            to_date=to_date,
            source="traffic_counts",
            zone=payload.get("zone"),
        )
        hotspot = max(
            heatmap["features"]["features"],
            key=lambda feature: feature["properties"]["count"],
            default=None,
        )
        data = {
            "period": {"from": from_date.isoformat(), "to": to_date.isoformat()},
            "zone": payload.get("zone"),
            "traffic": traffic,
            "fleet": {
                key: overview[key]
                for key in ("active_vehicles", "compliant", "non_compliant", "unknown")
            },
            "drivers": {
                key: drivers[key]
                for key in ("active_drivers", "assigned_drivers", "compliant", "non_compliant", "unknown")
            },
            "hotspot": hotspot,
        }
        sources = [
            *traffic_sources,
            {"tool": "get_vehicle_statistics", "count": overview["active_vehicles"]},
            {"tool": "get_driver_statistics", "count": drivers["active_drivers"]},
            {"tool": "get_traffic_heatmap", "count": len(heatmap["features"]["features"])},
        ]
        limitations = [
            *traffic.get("limitations", []),
            "Le point chaud indique une concentration observée, pas une saturation certaine.",
        ]
        tool_names = ()
        question = "Interprète les faits, le niveau de concentration, le point chaud et les options de vérification à proposer au décideur."
    elif agent == AgentName.ADVISOR:
        quota_arguments = {"proposed_quota": payload["proposed_quota"]}
        if payload.get("zone") is not None:
            quota_arguments["zone"] = payload["zone"]
        data, sources = _append_source_data(
            name="simulate_quota",
            arguments=quota_arguments,
            actor=actor,
        )
        limitations = list(data.get("limitations", []))
        tool_names = ()
        question = "Explique ce scénario de quota sans émettre de recommandation."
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
