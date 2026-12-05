from django.urls import path

from apps.notifications import api

app_name = "notifications_api"

urlpatterns = [
    path(
        "notifications/unread-count/",
        api.NotificationUnreadCountView.as_view(),
        name="unread-count",
    ),
    path(
        "notifications/read-all/",
        api.NotificationReadAllView.as_view(),
        name="read-all",
    ),
    path(
        "notifications/<uuid:pk>/read/",
        api.NotificationReadView.as_view(),
        name="read",
    ),
    path("notifications/", api.NotificationListView.as_view(), name="list"),
    path(
        "notifications/ussd-simulation/",
        api.UssdExpirySimulationView.as_view(),
        name="ussd-simulation",
    ),
]
