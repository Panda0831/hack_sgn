import logging

from celery import shared_task
from django.db import DatabaseError

from apps.ai_agents import services
from apps.ai_agents.models import AgentRunStatus
from apps.ai_agents.provider import AIServiceError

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
