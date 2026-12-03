from django.urls import path

from apps.mobility import api

app_name = "mobility_api"

urlpatterns = [
    path("shifts/start/", api.ShiftStartView.as_view(), name="shift-start"),
    path("shifts/end/", api.ShiftEndView.as_view(), name="shift-end"),
    path("shifts/", api.ShiftListView.as_view(), name="shift-list"),
    path(
        "traffic-counts/",
        api.TrafficCountListCreateView.as_view(),
        name="traffic-count-list",
    ),
]
