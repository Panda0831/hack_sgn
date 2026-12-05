import logging

from celery import shared_task
from django.db import DatabaseError, transaction

from apps.ai_agents import services
from apps.ai_agents.models import AgentName, AgentRun, AgentRunStatus
from apps.ai_agents.provider import AIServiceError
from apps.control.models import (
    AuthorityReport,
    AuthorityReportAnalysisStatus,
    FraudSeverity,
)

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=2, default_retry_delay=30)
def generate_report(self, run_id):
    run = services.mark_report_running(run_id)
    if run is None:
        return {"status": "SKIPPED"}

    try:
        result = services.generate_report_result(run)
    except AIServiceError as error:
        if error.retryable and self.request.retries < self.max_retries:
            services.mark_report_queued(run_id)
            raise self.retry(exc=error) from error
        services.mark_report_failed(run_id, failure_code=error.failure_code)
        return {"status": AgentRunStatus.FAILED}
    except DatabaseError as error:
        logger.exception("Database error generating AI report %s", run_id)
        if self.request.retries < self.max_retries:
            services.mark_report_queued(run_id)
            raise self.retry(exc=error) from error
        services.mark_report_failed(run_id, failure_code="DATABASE_ERROR")
        return {"status": AgentRunStatus.FAILED}
    except Exception:
        logger.exception("Unexpected error generating AI report %s", run_id)
        services.mark_report_failed(run_id, failure_code="INTERNAL_ERROR")
        raise

    services.mark_report_succeeded(run_id, result)
    return {"status": AgentRunStatus.SUCCEEDED}


@shared_task(bind=True, max_retries=2, default_retry_delay=30)
def analyze_authority_report_fraud(self, report_id):
    with transaction.atomic():
        report = (
            AuthorityReport.objects.select_for_update()
            .select_related("reporter", "context_vehicle", "context_driver")
            .filter(pk=report_id)
            .first()
        )
        if report is None or report.fraud_analysis_status != AuthorityReportAnalysisStatus.PENDING:
            return {"status": "SKIPPED"}
        report.fraud_analysis_status = AuthorityReportAnalysisStatus.RUNNING
        report.save(update_fields=("fraud_analysis_status", "updated_at"))

    payload = {
        "vehicle_id": str(report.context_vehicle_id) if report.context_vehicle_id else None,
        "driver_id": str(report.context_driver_id) if report.context_driver_id else None,
        "longitude": report.location.x,
        "latitude": report.location.y,
        "observed_at": report.observed_at,
    }
    prepared = None
    try:
        prepared = services.prepare_agent(
            agent=AgentName.FRAUD,
            actor=report.reporter,
            payload=payload,
        )
        result = services.generate_output(prepared)
    except AIServiceError:
        request_data = prepared["request_data"] if prepared else {}
        AuthorityReport.objects.filter(pk=report.pk).update(
            fraud_analysis_status=AuthorityReportAnalysisStatus.UNAVAILABLE,
            fraud_severity=request_data.get("severity", FraudSeverity.NONE),
            fraud_analysis={
                "answer": (
                    "L’analyse descriptive par IA est indisponible. Les indices "
                    "déterministes ci-dessous restent à examiner par un agent."
                ),
                "findings": request_data.get("findings", []),
                "limitations": [
                    "Aucune décision automatique n’a été prise.",
                    "L’analyse IA n’a pas pu être produite.",
                ],
            },
        )
        return {"status": AuthorityReportAnalysisStatus.UNAVAILABLE}
    except DatabaseError as error:
        logger.exception("Database error analyzing authority report %s", report_id)
        if self.request.retries < self.max_retries:
            AuthorityReport.objects.filter(pk=report.pk).update(
                fraud_analysis_status=AuthorityReportAnalysisStatus.PENDING
            )
            raise self.retry(exc=error) from error
        AuthorityReport.objects.filter(pk=report.pk).update(
            fraud_analysis_status=AuthorityReportAnalysisStatus.FAILED
        )
        return {"status": AuthorityReportAnalysisStatus.FAILED}
    except Exception:
        logger.exception("Unexpected MobiFraud error for authority report %s", report_id)
        request_data = prepared["request_data"] if prepared else {}
        AuthorityReport.objects.filter(pk=report.pk).update(
            fraud_analysis_status=AuthorityReportAnalysisStatus.FAILED,
            fraud_severity=request_data.get("severity", FraudSeverity.NONE),
            fraud_analysis={
                "answer": "L’analyse est en échec. Le signalement reste à examiner.",
                "findings": request_data.get("findings", []),
                "limitations": ["Aucune décision automatique n’a été prise."],
            },
        )
        raise

    run = AgentRun.objects.create(
        user=report.reporter,
        agent=AgentName.FRAUD,
        status=AgentRunStatus.SUCCEEDED,
        answer=result["answer"],
        sources=result["sources"],
        limitations=result["limitations"],
        request_data=prepared["request_data"],
    )
    request_data = prepared["request_data"]
    AuthorityReport.objects.filter(pk=report.pk).update(
        fraud_analysis_status=AuthorityReportAnalysisStatus.READY,
        fraud_severity=request_data.get("severity", FraudSeverity.NONE),
        fraud_analysis={
            "run_id": str(run.pk),
            "answer": run.answer,
            "sources": run.sources,
            "limitations": run.limitations,
            "findings": request_data.get("findings", []),
        },
    )
    return {"status": AuthorityReportAnalysisStatus.READY}
