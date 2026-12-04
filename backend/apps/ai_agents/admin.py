from django.contrib import admin

from apps.ai_agents.models import AgentRun


@admin.register(AgentRun)
class AgentRunAdmin(admin.ModelAdmin):
    list_display = ("id", "agent", "status", "user", "created_at")
    list_filter = ("agent", "status")
    readonly_fields = (
        "id",
        "user",
        "agent",
        "status",
        "answer",
        "sources",
        "limitations",
        "request_data",
        "failure_code",
        "created_at",
        "updated_at",
    )
    search_fields = ("id", "user__email")
