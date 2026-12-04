import uuid

from django.conf import settings
from django.db import models


class AgentName(models.TextChoices):
    ASSISTANT = "MobiAssistant", "MobiAssistant"
    VERIFY = "MobiVerify", "MobiVerify"
    FRAUD = "MobiFraud", "MobiFraud"
    PULSE = "MobiPulse", "MobiPulse"
    ADVISOR = "MobiAdvisor", "MobiAdvisor"


class AgentRunStatus(models.TextChoices):
    QUEUED = "QUEUED", "En attente"
    RUNNING = "RUNNING", "En cours"
    SUCCEEDED = "SUCCEEDED", "Terminé"
    FAILED = "FAILED", "Échec"


class AgentRun(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ai_agent_runs",
    )
    agent = models.CharField(max_length=32, choices=AgentName)
    status = models.CharField(
        max_length=16,
        choices=AgentRunStatus,
        default=AgentRunStatus.QUEUED,
    )
    answer = models.TextField(null=True, blank=True)
    sources = models.JSONField(default=list)
    limitations = models.JSONField(default=list)
    request_data = models.JSONField(default=dict)
    failure_code = models.CharField(max_length=40, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at", "id")
        indexes = [
            models.Index(
                fields=("user", "-created_at"),
                name="ai_run_user_created_idx",
            ),
            models.Index(
                fields=("status", "created_at"),
                name="ai_run_status_created_idx",
            ),
        ]

    def __str__(self):
        return f"{self.agent} {self.status} {self.pk}"
