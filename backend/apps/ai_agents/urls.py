from django.urls import path

from apps.ai_agents import api

app_name = "ai_agents_api"

urlpatterns = [
    path("ai/chat/", api.AgentChatView.as_view(), name="chat"),
    path("ai/verify/", api.AgentVerifyView.as_view(), name="verify"),
    path("ai/fraud/", api.AgentFraudView.as_view(), name="fraud"),
    path("ai/mobility/", api.AgentMobilityView.as_view(), name="mobility"),
    path("ai/advice/", api.AgentAdviceView.as_view(), name="advice"),
    path("ai/report/", api.AgentReportView.as_view(), name="report"),
    path("ai/history/", api.AgentHistoryListView.as_view(), name="history"),
    path(
        "ai/history/<uuid:pk>/",
        api.AgentHistoryDetailView.as_view(),
        name="history-detail",
    ),
]
