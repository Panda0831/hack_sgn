from io import BytesIO
from mimetypes import guess_type
from urllib.parse import quote, urlsplit

import segno
from django.conf import settings
from django.http import FileResponse, HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import UserRole
from apps.control import services
from apps.control.models import SubjectType
from apps.control.permissions import ControlPermission
from apps.control.selectors import (
    MUNICIPAL_ROLES,
    authority_reports_for,
    inspections_for,
)
from apps.control.serializers import (
    AuthorityReportCreateSerializer,
    AuthorityReportDecisionSerializer,
    AuthorityReportEvidenceMetadataSerializer,
    AuthorityReportEvidenceUploadSerializer,
    AuthorityReportSerializer,
    AuthorityReportTakeSerializer,
    InspectionCreateSerializer,
    InspectionSerializer,
    QRCodeSerializer,
    QRRevokeResponseSerializer,
    QRRevokeSerializer,
    QRVerifySerializer,
    SyncPullSerializer,
    SyncPushResponseSerializer,
    SyncPushSerializer,
    VerifyResultSerializer,
)
from apps.core.api import ErrorSerializer
from apps.core.pagination import StandardPagination

ERROR_RESPONSES = {
    400: ErrorSerializer,
    401: ErrorSerializer,
    403: ErrorSerializer,
    404: ErrorSerializer,
    409: ErrorSerializer,
    503: ErrorSerializer,
}

VERIFY_ROLES = (UserRole.POLICE, *MUNICIPAL_ROLES)


class SubjectQRView(APIView):
    permission_classes = (ControlPermission,)
    http_method_names = ["get", "post"]
    read_roles = (UserRole.OWNER, UserRole.DRIVER, *MUNICIPAL_ROLES)
    write_roles = (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN)
    subject_type = None

    @extend_schema(
        tags=["control"],
        responses={200: QRCodeSerializer, **ERROR_RESPONSES},
        description="Renvoie le QR actif du sujet. 404 si aucun QR actif.",
    )
    def get(self, request, pk):
        qr = services.get_active_qr(
            actor=request.user, subject_type=self.subject_type, subject_id=pk
        )
        return Response(QRCodeSerializer(qr).data)

    @extend_schema(
        tags=["control"],
        request=None,
        responses={201: QRCodeSerializer, **ERROR_RESPONSES},
        description="Émet un QR signé après validation du sujet. 409 si non validé ou déjà émis.",
    )
    def post(self, request, pk):
        qr = services.issue_qr(
            actor=request.user, subject_type=self.subject_type, subject_id=pk
        )
        return Response(QRCodeSerializer(qr).data, status=status.HTTP_201_CREATED)


class VehicleQRView(SubjectQRView):
    subject_type = SubjectType.VEHICLE


class DriverQRView(SubjectQRView):
    subject_type = SubjectType.DRIVER


class SubjectQRImageView(SubjectQRView):
    http_method_names = ["get"]

    def get(self, request, pk):
        qr = services.get_active_qr(
            actor=request.user, subject_type=self.subject_type, subject_id=pk
        )
        base_url = settings.PUBLIC_QR_BASE_URL
        if not base_url:
            origin = request.headers.get("Origin")
            if not origin:
                referer = request.headers.get("Referer", "")
                parsed_referer = urlsplit(referer)
                if parsed_referer.scheme and parsed_referer.netloc:
                    origin = f"{parsed_referer.scheme}://{parsed_referer.netloc}"
            base_url = origin or request.build_absolute_uri("/").rstrip("/")
        parsed = urlsplit(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username:
            return Response(
                {"code": "CONFIGURATION_ERROR", "message": "Adresse publique QR invalide", "details": {}},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        verify_url = (
            f"{base_url.rstrip('/')}/verifier/{self.subject_type.lower()}/"
            f"{quote(qr.token, safe='')}"
        )
        image = segno.make_qr(verify_url, error="M")
        output = BytesIO()
        image.save(output, kind="svg", scale=8, border=4, dark="#173d36", light="#ffffff")
        response = HttpResponse(output.getvalue(), content_type="image/svg+xml")
        response["Cache-Control"] = "no-store"
        response["Content-Disposition"] = 'inline; filename="mobi501-qr.svg"'
        response["X-Content-Type-Options"] = "nosniff"
        return response


class VehicleQRImageView(SubjectQRImageView):
    subject_type = SubjectType.VEHICLE


class DriverQRImageView(SubjectQRImageView):
    subject_type = SubjectType.DRIVER


class QRRevokeView(APIView):
    permission_classes = (ControlPermission,)
    http_method_names = ["post"]
    allowed_roles = (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN)

    @extend_schema(
        tags=["control"],
        request=QRRevokeSerializer,
        responses={200: QRRevokeResponseSerializer, **ERROR_RESPONSES},
        description="Révoque un QR. Une révocation déjà effectuée reste idempotente.",
    )
    def post(self, request, pk):
        serializer = QRRevokeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        qr = services.revoke_qr(
            actor=request.user, qr_id=pk, reason=serializer.validated_data["reason"]
        )
        return Response(QRRevokeResponseSerializer(qr).data)


class QRVerifyView(APIView):
    permission_classes = (ControlPermission,)
    http_method_names = ["post"]
    allowed_roles = VERIFY_ROLES

    @extend_schema(
        tags=["control"],
        request=QRVerifySerializer,
        responses={200: VerifyResultSerializer, **ERROR_RESPONSES},
        description="Vérifie les deux QR, les statuts, la conformité et l’affectation.",
    )
    def post(self, request):
        serializer = QRVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.verify_tokens(**serializer.validated_data)
        return Response(VerifyResultSerializer(result).data)


class PublicQRThrottle(SimpleRateThrottle):
    scope = "public_qr"
    rate = "60/hour"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class PublicQRVerifyView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (PublicQRThrottle,)
    http_method_names = ["get"]

    def get(self, request, subject_type, token):
        expected_type = subject_type.upper()
        if expected_type not in (SubjectType.DRIVER, SubjectType.VEHICLE):
            return Response({"valid": False, "status": "INVALID"})
        response = Response(
            services.verify_public_qr(token=token, expected_type=expected_type)
        )
        response["Cache-Control"] = "no-store"
        response["Referrer-Policy"] = "no-referrer"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class PublicQRPhotoView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (PublicQRThrottle,)
    http_method_names = ["get"]

    def get(self, request, token):
        photo = services.get_public_qr_photo(
            token=token, expected_type=SubjectType.DRIVER
        )
        content_type = guess_type(photo.name)[0] or "application/octet-stream"
        response = FileResponse(photo.open("rb"), content_type=content_type)
        response["Cache-Control"] = "no-store"
        response["Referrer-Policy"] = "no-referrer"
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return response


class InspectionListCreateView(generics.ListCreateAPIView):
    permission_classes = (ControlPermission,)
    http_method_names = ["get", "post"]
    read_roles = (UserRole.POLICE, *MUNICIPAL_ROLES)
    write_roles = (UserRole.POLICE,)
    pagination_class = StandardPagination

    def get_queryset(self):
        return inspections_for(self.request.user)

    def get_serializer_class(self):
        if self.request.method == "POST":
            return InspectionCreateSerializer
        return InspectionSerializer

    @extend_schema(
        tags=["control"],
        responses={200: InspectionSerializer(many=True), **ERROR_RESPONSES},
        description="Liste les inspections du policier courant ou toutes pour la mairie.",
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        tags=["control"],
        request=InspectionCreateSerializer,
        responses={201: InspectionSerializer, **ERROR_RESPONSES},
        description="Enregistre une inspection et calcule le résultat côté serveur.",
    )
    def post(self, request, *args, **kwargs):
        serializer = InspectionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        inspection, _ = services.create_inspection(
            actor=request.user, **serializer.validated_data
        )
        return Response(
            InspectionSerializer(inspection).data,
            status=status.HTTP_201_CREATED,
        )


class InspectionDetailView(generics.RetrieveAPIView):
    permission_classes = (ControlPermission,)
    http_method_names = ["get"]
    read_roles = (UserRole.POLICE, *MUNICIPAL_ROLES)
    serializer_class = InspectionSerializer

    def get_queryset(self):
        return inspections_for(self.request.user)

    @extend_schema(
        tags=["control"],
        responses={200: InspectionSerializer, **ERROR_RESPONSES},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class AuthorityReportListCreateView(generics.ListAPIView):
    permission_classes = (ControlPermission,)
    http_method_names = ["get", "post"]
    read_roles = (UserRole.POLICE, *MUNICIPAL_ROLES)
    write_roles = (UserRole.POLICE,)
    pagination_class = StandardPagination

    def get_queryset(self):
        return authority_reports_for(self.request.user)

    def get_serializer_class(self):
        if self.request.method == "POST":
            return AuthorityReportCreateSerializer
        return AuthorityReportSerializer

    @extend_schema(
        tags=["control"],
        responses={200: AuthorityReportSerializer(many=True), **ERROR_RESPONSES},
        description="Liste les signalements du policier courant ou la file municipale.",
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        tags=["control"],
        request=AuthorityReportCreateSerializer,
        responses={
            201: AuthorityReportSerializer,
            200: AuthorityReportSerializer,
            **ERROR_RESPONSES,
        },
        description="Crée un signalement sans modifier automatiquement le statut de la cible.",
    )
    def post(self, request, *args, **kwargs):
        serializer = AuthorityReportCreateSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        report, result = serializer.save()
        return Response(
            AuthorityReportSerializer(
                report,
                context={"request": request},
            ).data,
            status=status.HTTP_201_CREATED if result == "ACCEPTED" else status.HTTP_200_OK,
        )


class AuthorityReportDetailView(generics.RetrieveAPIView):
    permission_classes = (ControlPermission,)
    http_method_names = ["get"]
    read_roles = (UserRole.POLICE, *MUNICIPAL_ROLES)
    serializer_class = AuthorityReportSerializer

    def get_queryset(self):
        return authority_reports_for(self.request.user)

    @extend_schema(
        tags=["control"],
        responses={200: AuthorityReportSerializer, **ERROR_RESPONSES},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class AuthorityReportEvidenceView(APIView):
    permission_classes = (ControlPermission,)
    http_method_names = ["get", "post"]
    read_roles = MUNICIPAL_ROLES
    write_roles = (UserRole.POLICE,)
    parser_classes = (MultiPartParser, FormParser)

    @extend_schema(
        tags=["control"],
        responses={200: AuthorityReportEvidenceMetadataSerializer(many=True), **ERROR_RESPONSES},
        description="Liste les métadonnées des preuves privées d’un signalement municipal.",
    )
    def get(self, request, pk):
        evidence = services.list_authority_report_evidence(
            actor=request.user,
            report_id=pk,
        )
        return Response(AuthorityReportEvidenceMetadataSerializer(evidence, many=True).data)

    @extend_schema(
        tags=["control"],
        request=AuthorityReportEvidenceUploadSerializer,
        responses={
            200: AuthorityReportSerializer,
            201: AuthorityReportSerializer,
            **ERROR_RESPONSES,
        },
        description="Ajoute jusqu’à trois preuves privées au signalement du policier.",
    )
    def post(self, request, pk):
        serializer = AuthorityReportEvidenceUploadSerializer(
            data=request.data,
            context={"request": request, "report_id": pk},
        )
        serializer.is_valid(raise_exception=True)
        report, created_count = serializer.save()
        return Response(
            AuthorityReportSerializer(
                report,
                context={"request": request},
            ).data,
            status=status.HTTP_201_CREATED if created_count else status.HTTP_200_OK,
        )


class AuthorityReportEvidenceFileView(APIView):
    permission_classes = (ControlPermission,)
    http_method_names = ["get"]
    allowed_roles = MUNICIPAL_ROLES

    @extend_schema(
        tags=["control"],
        responses={200: {"type": "string", "format": "binary"}, **ERROR_RESPONSES},
        description="Diffuse une preuve privée après contrôle du rôle et du signalement.",
    )
    def get(self, request, pk, evidence_id):
        evidence = services.get_authority_report_evidence(
            actor=request.user,
            report_id=pk,
            evidence_id=evidence_id,
        )
        content_type = guess_type(evidence.file.name)[0] or "application/octet-stream"
        response = FileResponse(evidence.file.open("rb"), content_type=content_type)
        response["Cache-Control"] = "no-store"
        response["Referrer-Policy"] = "no-referrer"
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Security-Policy"] = "default-src 'none'; sandbox"
        response["Content-Disposition"] = "inline" if content_type.startswith("image/") else "attachment"
        return response


class AuthorityReportTakeView(APIView):
    permission_classes = (ControlPermission,)
    http_method_names = ["post"]
    allowed_roles = MUNICIPAL_ROLES

    @extend_schema(
        tags=["control"],
        request=None,
        responses={200: AuthorityReportSerializer, **ERROR_RESPONSES},
        description="Prend en charge un signalement soumis.",
    )
    def post(self, request, pk):
        serializer = AuthorityReportTakeSerializer(
            data=request.data,
            context={"request": request, "report_id": pk},
        )
        serializer.is_valid(raise_exception=True)
        return Response(
            AuthorityReportSerializer(
                serializer.save(),
                context={"request": request},
            ).data
        )


class AuthorityReportDecisionView(APIView):
    permission_classes = (ControlPermission,)
    http_method_names = ["post"]
    allowed_roles = MUNICIPAL_ROLES

    @extend_schema(
        tags=["control"],
        request=AuthorityReportDecisionSerializer,
        responses={200: AuthorityReportSerializer, **ERROR_RESPONSES},
        description="Confirme ou classe manuellement un signalement pris en charge.",
    )
    def post(self, request, pk):
        serializer = AuthorityReportDecisionSerializer(
            data=request.data,
            context={"request": request, "report_id": pk},
        )
        serializer.is_valid(raise_exception=True)
        return Response(
            AuthorityReportSerializer(
                serializer.save(),
                context={"request": request},
            ).data
        )


class SyncPullView(APIView):
    permission_classes = (ControlPermission,)
    http_method_names = ["get"]
    allowed_roles = (UserRole.POLICE,)

    @extend_schema(
        tags=["control"],
        responses={200: SyncPullSerializer, **ERROR_RESPONSES},
        description="Snapshot minimal autorisé pour le cache mobile de contrôle.",
    )
    def get(self, request):
        data = services.sync_pull(actor=request.user)
        return Response(SyncPullSerializer(data).data)


class SyncPushView(APIView):
    permission_classes = (ControlPermission,)
    http_method_names = ["post"]
    allowed_roles = (UserRole.POLICE,)

    @extend_schema(
        tags=["control"],
        request=SyncPushSerializer,
        responses={200: SyncPushResponseSerializer, **ERROR_RESPONSES},
        description="Pousse des inspections hors ligne avec idempotence par client_id.",
    )
    def post(self, request):
        serializer = SyncPushSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        results = services.sync_push(
            actor=request.user, items=serializer.validated_data["items"]
        )
        report_results = services.sync_push_reports(
            actor=request.user,
            reports=serializer.validated_data["reports"],
        )
        return Response({"results": results, "report_results": report_results})
