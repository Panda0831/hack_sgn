from django.urls import path

from apps.control import api

app_name = "control_api"

urlpatterns = [
    path(
        "vehicles/<uuid:pk>/qr/",
        api.VehicleQRView.as_view(),
        name="vehicle-qr",
    ),
    path(
        "drivers/<uuid:pk>/qr/",
        api.DriverQRView.as_view(),
        name="driver-qr",
    ),
    path(
        "vehicles/<uuid:pk>/qr/image/",
        api.VehicleQRImageView.as_view(),
        name="vehicle-qr-image",
    ),
    path(
        "drivers/<uuid:pk>/qr/image/",
        api.DriverQRImageView.as_view(),
        name="driver-qr-image",
    ),
    path(
        "qr/public/drivers/<str:token>/photo/",
        api.PublicQRPhotoView.as_view(),
        name="public-qr-photo",
    ),
    path(
        "qr/public/<str:subject_type>/<str:token>/",
        api.PublicQRVerifyView.as_view(),
        name="public-qr-verify",
    ),
    path(
        "qr/<uuid:pk>/revoke/",
        api.QRRevokeView.as_view(),
        name="qr-revoke",
    ),
    path("qr/verify/", api.QRVerifyView.as_view(), name="qr-verify"),
    path(
        "inspections/",
        api.InspectionListCreateView.as_view(),
        name="inspection-list",
    ),
    path(
        "inspections/<uuid:pk>/",
        api.InspectionDetailView.as_view(),
        name="inspection-detail",
    ),
    path(
        "authority-reports/",
        api.AuthorityReportListCreateView.as_view(),
        name="authority-report-list",
    ),
    path(
        "authority-reports/<uuid:pk>/",
        api.AuthorityReportDetailView.as_view(),
        name="authority-report-detail",
    ),
    path(
        "authority-reports/<uuid:pk>/evidence/",
        api.AuthorityReportEvidenceView.as_view(),
        name="authority-report-evidence",
    ),
    path(
        "authority-reports/<uuid:pk>/evidence/<uuid:evidence_id>/",
        api.AuthorityReportEvidenceFileView.as_view(),
        name="authority-report-evidence-file",
    ),
    path(
        "authority-reports/<uuid:pk>/take/",
        api.AuthorityReportTakeView.as_view(),
        name="authority-report-take",
    ),
    path(
        "authority-reports/<uuid:pk>/decision/",
        api.AuthorityReportDecisionView.as_view(),
        name="authority-report-decision",
    ),
    path("sync/pull/", api.SyncPullView.as_view(), name="sync-pull"),
    path("sync/push/", api.SyncPushView.as_view(), name="sync-push"),
]
