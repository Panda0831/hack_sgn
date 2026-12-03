from django.urls import path

from apps.core.api import HealthView, TeamSchemaView

app_name = "core_api"
urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("schema/", TeamSchemaView.as_view(), name="schema"),
]
