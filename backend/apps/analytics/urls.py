from django.urls import path

from apps.analytics import api

app_name = "analytics_api"

urlpatterns = [
    path("analytics/overview/", api.AnalyticsOverviewView.as_view(), name="overview"),
    path("analytics/drivers/", api.AnalyticsDriversView.as_view(), name="drivers"),
    path("analytics/heatmap/", api.AnalyticsHeatmapView.as_view(), name="heatmap"),
    path("analytics/anomalies/", api.AnalyticsAnomaliesView.as_view(), name="anomalies"),
    path("analytics/traffic/", api.AnalyticsTrafficView.as_view(), name="traffic"),
    path(
        "analytics/simulation/",
        api.AnalyticsSimulationView.as_view(),
        name="simulation",
    ),
]
