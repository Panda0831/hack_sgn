from django.urls import path

from apps.registry import api

app_name = "registry_api"

urlpatterns = [
    path("owners/", api.OwnerListCreateView.as_view(), name="owner-list"),
    path("owners/<uuid:pk>/", api.OwnerDetailView.as_view(), name="owner-detail"),
    path(
        "owners/<uuid:pk>/validate/",
        api.OwnerValidateView.as_view(),
        name="owner-validate",
    ),
    path("drivers/", api.DriverListCreateView.as_view(), name="driver-list"),
    path("drivers/<uuid:pk>/", api.DriverDetailView.as_view(), name="driver-detail"),
    path(
        "drivers/<uuid:pk>/validate/",
        api.DriverValidateView.as_view(),
        name="driver-validate",
    ),
    path("vehicles/", api.VehicleListCreateView.as_view(), name="vehicle-list"),
    path(
        "vehicles/<uuid:pk>/",
        api.VehicleDetailView.as_view(),
        name="vehicle-detail",
    ),
    path(
        "vehicles/<uuid:pk>/validate/",
        api.VehicleValidateView.as_view(),
        name="vehicle-validate",
    ),
    path("documents/", api.DocumentListCreateView.as_view(), name="document-list"),
    path(
        "documents/<uuid:pk>/",
        api.DocumentDetailView.as_view(),
        name="document-detail",
    ),
    path(
        "documents/<uuid:pk>/validate/",
        api.DocumentValidateView.as_view(),
        name="document-validate",
    ),
    path(
        "issued-documents/issue/",
        api.IssueIssuedDocumentView.as_view(),
        name="issued-document-issue",
    ),
    path(
        "issued-documents/verify/<str:token>/",
        api.IssuedDocumentVerifyView.as_view(),
        name="issued-document-verify",
    ),
    path(
        "issued-documents/",
        api.IssuedDocumentListView.as_view(),
        name="issued-document-list",
    ),
    path(
        "issued-documents/<uuid:pk>/download/",
        api.IssuedDocumentDownloadView.as_view(),
        name="issued-document-download",
    ),
    path(
        "issued-documents/<uuid:pk>/revoke/",
        api.IssuedDocumentRevokeView.as_view(),
        name="issued-document-revoke",
    ),
    path(
        "issued-documents/<uuid:pk>/",
        api.IssuedDocumentDetailView.as_view(),
        name="issued-document-detail",
    ),
    path(
        "assignments/",
        api.AssignmentListCreateView.as_view(),
        name="assignment-list",
    ),
    path(
        "assignments/<uuid:pk>/",
        api.AssignmentDetailView.as_view(),
        name="assignment-detail",
    ),
]
