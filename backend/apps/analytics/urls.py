from django.urls import path

from apps.analytics import api, dashboard_trends, mobility_pulse

app_name = "analytics_api"

urlpatterns = [
    path("analytics/overview/", api.AnalyticsOverviewView.as_view(), name="overview"),
    path(
        "analytics/dashboard-trends/",
        dashboard_trends.DashboardTrendsView.as_view(),
        name="dashboard-trends",
    ),
    path(
        "analytics/mobility-pulse/",
        mobility_pulse.MobilityPulseView.as_view(),
        name="mobility-pulse",
    ),
    path("analytics/drivers/", api.AnalyticsDriversView.as_view(), name="drivers"),
    path("analytics/heatmap/", api.AnalyticsHeatmapView.as_view(), name="heatmap"),
    path(
        "analytics/inspection-frequency/",
        api.AnalyticsInspectionFrequencyView.as_view(),
        name="inspection-frequency",
    ),
    path("analytics/anomalies/", api.AnalyticsAnomaliesView.as_view(), name="anomalies"),
    path("analytics/traffic/", api.AnalyticsTrafficView.as_view(), name="traffic"),
    path(
        "analytics/simulation/",
        api.AnalyticsSimulationView.as_view(),
        name="simulation",
    ),
]
