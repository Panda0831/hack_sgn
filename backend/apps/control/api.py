from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import UserRole
from apps.control import services
from apps.control.models import SubjectType
from apps.control.permissions import ControlPermission
from apps.control.selectors import MUNICIPAL_ROLES, inspections_for
from apps.control.serializers import (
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
        return Response({"results": results})
