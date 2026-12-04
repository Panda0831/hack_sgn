from uuid import UUID

from django.core.exceptions import SuspiciousFileOperation
from django.db.models import Q
from django.http import FileResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import UserRole
from apps.core.api import ErrorSerializer
from apps.core.errors import Conflict, DependencyUnavailable
from apps.core.pagination import StandardPagination
from apps.registry.models import (
    Document,
    Driver,
    IssuedDocumentStatus,
    IssuedDocumentType,
    Owner,
    ValidationAudit,
    Vehicle,
)
from apps.registry.permissions import RegistryPermission
from apps.registry.selectors import (
    assignments_for,
    documents_for,
    drivers_for,
    issued_document_for,
    issued_documents_for,
    owners_for,
    vehicles_for,
    writable_assignments_for,
    writable_documents_for,
    writable_drivers_for,
    writable_owners_for,
    writable_vehicles_for,
)
from apps.registry.serializers import (
    AssignmentCreateSerializer,
    AssignmentSerializer,
    AssignmentUpdateSerializer,
    DeactivationSerializer,
    DocumentCreateSerializer,
    DocumentSerializer,
    DocumentUpdateSerializer,
    DriverCreateSerializer,
    DriverSerializer,
    IssuedDocumentSerializer,
    IssueIssuedDocumentSerializer,
    OwnerCreateSerializer,
    OwnerSerializer,
    ProfileUpdateSerializer,
    RegistryHistoryEntrySerializer,
    RenewIssuedDocumentSerializer,
    RevokeIssuedDocumentSerializer,
    ValidationSerializer,
    VehicleCreateSerializer,
    VehicleSerializer,
    VehicleUpdateSerializer,
    VerifyIssuedDocumentSerializer,
)
from apps.registry.services import (
    deactivate_registry_object,
    validate_registry_object,
    verify_issued_document,
)

READ_ROLES = (
    UserRole.OWNER,
    UserRole.DRIVER,
    UserRole.MUNICIPAL_AGENT,
    UserRole.DECISION_MAKER,
    UserRole.ADMIN,
)
MUNICIPAL_WRITE_ROLES = (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN)
OWNER_WRITE_ROLES = (*MUNICIPAL_WRITE_ROLES, UserRole.OWNER)
DRIVER_WRITE_ROLES = (*MUNICIPAL_WRITE_ROLES, UserRole.DRIVER)
DOCUMENT_WRITE_ROLES = (*MUNICIPAL_WRITE_ROLES, UserRole.OWNER, UserRole.DRIVER)
ASSIGNMENT_WRITE_ROLES = (*MUNICIPAL_WRITE_ROLES, UserRole.OWNER, UserRole.DRIVER)
ERROR_RESPONSES = {
    400: ErrorSerializer,
    401: ErrorSerializer,
    403: ErrorSerializer,
    404: ErrorSerializer,
    409: ErrorSerializer,
    429: ErrorSerializer,
    503: ErrorSerializer,
}

ISSUED_DOCUMENT_READ_ROLES = (
    UserRole.OWNER,
    UserRole.DRIVER,
    UserRole.MUNICIPAL_AGENT,
    UserRole.ADMIN,
)
ISSUED_DOCUMENT_VERIFY_ROLES = (UserRole.POLICE, UserRole.MUNICIPAL_AGENT, UserRole.ADMIN)


class ReadOutputMixin:
    read_serializer_class = None

    def get_read_serializer(self, instance):
        return self.read_serializer_class(
            instance, context=self.get_serializer_context()
        )

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()
        output = self.get_read_serializer(instance)
        headers = self.get_success_headers(output.data)
        return Response(output.data, status=status.HTTP_201_CREATED, headers=headers)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()
        return Response(self.get_read_serializer(instance).data)


class OwnerListCreateView(ReadOutputMixin, generics.ListCreateAPIView):
    http_method_names = ["get", "post"]
    permission_classes = (RegistryPermission,)
    read_roles = READ_ROLES
    write_roles = OWNER_WRITE_ROLES
    read_serializer_class = OwnerSerializer
    pagination_class = StandardPagination
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    def get_queryset(self):
        return owners_for(self.request.user)

    def get_serializer_class(self):
        if self.request.method == "POST":
            return OwnerCreateSerializer
        return OwnerSerializer

    @extend_schema(
        tags=["registry"],
        responses={200: OwnerSerializer(many=True), **ERROR_RESPONSES},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        tags=["registry"],
        request=OwnerCreateSerializer,
        responses={201: OwnerSerializer, **ERROR_RESPONSES},
        description="Crée un profil propriétaire municipal, avec ou sans compte de connexion.",
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class OwnerDetailView(ReadOutputMixin, generics.RetrieveUpdateAPIView):
    permission_classes = (RegistryPermission,)
    read_roles = READ_ROLES
    write_roles = (*MUNICIPAL_WRITE_ROLES, UserRole.OWNER)
    read_serializer_class = OwnerSerializer
    http_method_names = ["get", "patch"]
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    def get_queryset(self):
        if self.request.method in SAFE_METHODS:
            return owners_for(self.request.user)
        return writable_owners_for(self.request.user)

    def get_serializer_class(self):
        if self.request.method == "PATCH":
            return ProfileUpdateSerializer
        return OwnerSerializer

    @extend_schema(tags=["registry"], responses={200: OwnerSerializer, **ERROR_RESPONSES})
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        tags=["registry"],
        request=ProfileUpdateSerializer,
        responses={200: OwnerSerializer, **ERROR_RESPONSES},
        description="Modifie le prénom, le nom et le téléphone du profil courant.",
    )
    def patch(self, request, *args, **kwargs):
        return super().partial_update(request, *args, **kwargs)


class OwnerValidateView(APIView):
    permission_classes = (RegistryPermission,)
    write_roles = MUNICIPAL_WRITE_ROLES
    http_method_names = ["post"]

    @extend_schema(
        tags=["registry"],
        request=ValidationSerializer,
        responses={200: OwnerSerializer, **ERROR_RESPONSES},
        description="Validation municipale auditée d’un profil propriétaire.",
    )
    def post(self, request, pk):
        owner = generics.get_object_or_404(Owner, pk=pk)
        serializer = ValidationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        owner = validate_registry_object(
            obj=owner, actor=request.user, **serializer.validated_data
        )
        return Response(OwnerSerializer(owner).data)


class RegistryHistoryView(APIView):
    permission_classes = (RegistryPermission,)
    read_roles = (UserRole.MUNICIPAL_AGENT, UserRole.DECISION_MAKER, UserRole.ADMIN)
    write_roles = ()
    http_method_names = ["get"]
    entity_type = None
    model = None

    @extend_schema(
        tags=["registry"],
        responses={200: RegistryHistoryEntrySerializer(many=True), **ERROR_RESPONSES},
    )
    def get(self, request, pk):
        if not self.model.objects.filter(pk=pk).exists():
            raise NotFound()
        entries = ValidationAudit.objects.filter(
            entity_type=self.entity_type,
            entity_id=pk,
        ).select_related("actor")
        return Response([
            {
                "id": str(entry.pk),
                "decision": entry.decision,
                "reason": entry.reason,
                "actor_id": str(entry.actor_id),
                "created_at": entry.created_at,
            }
            for entry in entries
        ])


class OwnerHistoryView(RegistryHistoryView):
    entity_type = "OWNER"
    model = Owner


class DriverHistoryView(RegistryHistoryView):
    entity_type = "DRIVER"
    model = Driver


class VehicleHistoryView(RegistryHistoryView):
    entity_type = "VEHICLE"
    model = Vehicle


class DriverListCreateView(ReadOutputMixin, generics.ListCreateAPIView):
    http_method_names = ["get", "post"]
    permission_classes = (RegistryPermission,)
    read_roles = READ_ROLES
    write_roles = DRIVER_WRITE_ROLES
    read_serializer_class = DriverSerializer
    pagination_class = StandardPagination
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    def get_queryset(self):
        return drivers_for(self.request.user)

    def get_serializer_class(self):
        if self.request.method == "POST":
            return DriverCreateSerializer
        return DriverSerializer

    @extend_schema(
        tags=["registry"],
        responses={200: DriverSerializer(many=True), **ERROR_RESPONSES},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        tags=["registry"],
        request=DriverCreateSerializer,
        responses={201: DriverSerializer, **ERROR_RESPONSES},
        description="Crée un profil chauffeur municipal, avec ou sans compte de connexion.",
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class DriverDetailView(ReadOutputMixin, generics.RetrieveUpdateAPIView):
    permission_classes = (RegistryPermission,)
    read_roles = READ_ROLES
    write_roles = (*MUNICIPAL_WRITE_ROLES, UserRole.DRIVER)
    read_serializer_class = DriverSerializer
    http_method_names = ["get", "patch"]
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    def get_queryset(self):
        if self.request.method in SAFE_METHODS:
            return drivers_for(self.request.user)
        return writable_drivers_for(self.request.user)

    def get_serializer_class(self):
        if self.request.method == "PATCH":
            return ProfileUpdateSerializer
        return DriverSerializer

    @extend_schema(tags=["registry"], responses={200: DriverSerializer, **ERROR_RESPONSES})
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        tags=["registry"],
        request=ProfileUpdateSerializer,
        responses={200: DriverSerializer, **ERROR_RESPONSES},
        description="Modifie le prénom, le nom et le téléphone du profil courant.",
    )
    def patch(self, request, *args, **kwargs):
        return super().partial_update(request, *args, **kwargs)


class DriverValidateView(APIView):
    permission_classes = (RegistryPermission,)
    write_roles = MUNICIPAL_WRITE_ROLES
    http_method_names = ["post"]

    @extend_schema(
        tags=["registry"],
        request=ValidationSerializer,
        responses={200: DriverSerializer, **ERROR_RESPONSES},
        description="Validation municipale auditée d’un profil chauffeur.",
    )
    def post(self, request, pk):
        driver = generics.get_object_or_404(Driver, pk=pk)
        serializer = ValidationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        driver = validate_registry_object(
            obj=driver, actor=request.user, **serializer.validated_data
        )
        return Response(DriverSerializer(driver).data)


class OwnerDeactivateView(APIView):
    permission_classes = (RegistryPermission,)
    write_roles = MUNICIPAL_WRITE_ROLES
    http_method_names = ["post"]

    @extend_schema(
        tags=["registry"], request=DeactivationSerializer,
        responses={200: OwnerSerializer, **ERROR_RESPONSES},
        description="Désactive un profil sans supprimer son dossier.",
    )
    def post(self, request, pk):
        serializer = DeactivationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data["reason"]
        owner = generics.get_object_or_404(Owner, pk=pk)
        owner = deactivate_registry_object(obj=owner, actor=request.user, reason=reason)
        return Response(OwnerSerializer(owner).data)


class DriverDeactivateView(APIView):
    permission_classes = (RegistryPermission,)
    write_roles = MUNICIPAL_WRITE_ROLES
    http_method_names = ["post"]

    @extend_schema(
        tags=["registry"], request=DeactivationSerializer,
        responses={200: DriverSerializer, **ERROR_RESPONSES},
        description="Désactive un profil sans supprimer son dossier.",
    )
    def post(self, request, pk):
        serializer = DeactivationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data["reason"]
        driver = generics.get_object_or_404(Driver, pk=pk)
        driver = deactivate_registry_object(obj=driver, actor=request.user, reason=reason)
        return Response(DriverSerializer(driver).data)


class VehicleListCreateView(ReadOutputMixin, generics.ListCreateAPIView):
    http_method_names = ["get", "post"]
    permission_classes = (RegistryPermission,)
    read_roles = READ_ROLES
    write_roles = (*MUNICIPAL_WRITE_ROLES, UserRole.OWNER)
    read_serializer_class = VehicleSerializer
    pagination_class = StandardPagination
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    def get_queryset(self):
        return vehicles_for(self.request.user)

    def get_serializer_class(self):
        if self.request.method == "POST":
            return VehicleCreateSerializer
        return VehicleSerializer

    @extend_schema(
        tags=["registry"],
        responses={200: VehicleSerializer(many=True), **ERROR_RESPONSES},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        tags=["registry"],
        request=VehicleCreateSerializer,
        responses={201: VehicleSerializer, **ERROR_RESPONSES},
        description="Crée un véhicule municipal ou, pour un propriétaire, le sien.",
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class VehicleDetailView(ReadOutputMixin, generics.RetrieveUpdateAPIView):
    permission_classes = (RegistryPermission,)
    read_roles = READ_ROLES
    write_roles = (*MUNICIPAL_WRITE_ROLES, UserRole.OWNER)
    read_serializer_class = VehicleSerializer
    http_method_names = ["get", "patch"]
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    def get_queryset(self):
        if self.request.method in SAFE_METHODS:
            return vehicles_for(self.request.user)
        return writable_vehicles_for(self.request.user)

    def get_serializer_class(self):
        if self.request.method == "PATCH":
            return VehicleUpdateSerializer
        return VehicleSerializer

    @extend_schema(tags=["registry"], responses={200: VehicleSerializer, **ERROR_RESPONSES})
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        tags=["registry"],
        request=VehicleUpdateSerializer,
        responses={200: VehicleSerializer, **ERROR_RESPONSES},
    )
    def patch(self, request, *args, **kwargs):
        return super().partial_update(request, *args, **kwargs)


class VehicleValidateView(APIView):
    permission_classes = (RegistryPermission,)
    write_roles = MUNICIPAL_WRITE_ROLES
    http_method_names = ["post"]

    @extend_schema(
        tags=["registry"],
        request=ValidationSerializer,
        responses={200: VehicleSerializer, **ERROR_RESPONSES},
        description="Validation municipale auditée d’un véhicule.",
    )
    def post(self, request, pk):
        vehicle = generics.get_object_or_404(Vehicle, pk=pk)
        serializer = ValidationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        vehicle = validate_registry_object(
            obj=vehicle, actor=request.user, **serializer.validated_data
        )
        return Response(VehicleSerializer(vehicle).data)


class VehicleDeactivateView(APIView):
    permission_classes = (RegistryPermission,)
    write_roles = MUNICIPAL_WRITE_ROLES
    http_method_names = ["post"]

    @extend_schema(
        tags=["registry"], request=DeactivationSerializer,
        responses={200: VehicleSerializer, **ERROR_RESPONSES},
        description="Désactive un véhicule sans supprimer son dossier.",
    )
    def post(self, request, pk):
        serializer = DeactivationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data["reason"]
        vehicle = generics.get_object_or_404(Vehicle, pk=pk)
        vehicle = deactivate_registry_object(obj=vehicle, actor=request.user, reason=reason)
        return Response(VehicleSerializer(vehicle).data)


class DocumentListCreateView(ReadOutputMixin, generics.ListCreateAPIView):
    http_method_names = ["get", "post"]
    permission_classes = (RegistryPermission,)
    read_roles = READ_ROLES
    write_roles = DOCUMENT_WRITE_ROLES
    read_serializer_class = DocumentSerializer
    pagination_class = StandardPagination
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    def get_queryset(self):
        return documents_for(self.request.user)

    def get_serializer_class(self):
        if self.request.method == "POST":
            return DocumentCreateSerializer
        return DocumentSerializer

    @extend_schema(
        tags=["registry"],
        responses={200: DocumentSerializer(many=True), **ERROR_RESPONSES},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        tags=["registry"],
        request=DocumentCreateSerializer,
        responses={201: DocumentSerializer, **ERROR_RESPONSES},
        description="Dépose un document privé pour un véhicule ou un chauffeur.",
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class DocumentDetailView(ReadOutputMixin, generics.RetrieveUpdateAPIView):
    permission_classes = (RegistryPermission,)
    read_roles = READ_ROLES
    write_roles = DOCUMENT_WRITE_ROLES
    read_serializer_class = DocumentSerializer
    http_method_names = ["get", "patch"]
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    def get_queryset(self):
        if self.request.method in SAFE_METHODS:
            return documents_for(self.request.user)
        return writable_documents_for(self.request.user)

    def get_serializer_class(self):
        if self.request.method == "PATCH":
            return DocumentUpdateSerializer
        return DocumentSerializer

    @extend_schema(tags=["registry"], responses={200: DocumentSerializer, **ERROR_RESPONSES})
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        tags=["registry"],
        request=DocumentUpdateSerializer,
        responses={200: DocumentSerializer, **ERROR_RESPONSES},
    )
    def patch(self, request, *args, **kwargs):
        return super().partial_update(request, *args, **kwargs)


class DocumentFileView(APIView):
    permission_classes = (RegistryPermission,)
    read_roles = READ_ROLES
    write_roles = ()
    http_method_names = ["get"]

    @extend_schema(
        tags=["registry"],
        responses={200: OpenApiTypes.BINARY, **ERROR_RESPONSES},
        description="Prévisualise ou télécharge le justificatif privé numérisé.",
    )
    def get(self, request, pk):
        document = writable_documents_for(request.user).filter(pk=pk).first()
        if document is None:
            document = documents_for(request.user).filter(pk=pk).first()
        if document is None:
            raise NotFound()
        try:
            file_object = document.file.open("rb")
        except (OSError, SuspiciousFileOperation) as exc:
            raise DependencyUnavailable("Le stockage des justificatifs est indisponible.") from exc
        return FileResponse(
            file_object,
            as_attachment=False,
            filename=document.file.name.rsplit("/", 1)[-1],
        )


class DocumentValidateView(APIView):
    permission_classes = (RegistryPermission,)
    write_roles = MUNICIPAL_WRITE_ROLES
    http_method_names = ["post"]

    @extend_schema(
        tags=["registry"],
        request=ValidationSerializer,
        responses={200: DocumentSerializer, **ERROR_RESPONSES},
        description="Validation municipale auditée d’un document non expiré.",
    )
    def post(self, request, pk):
        document = generics.get_object_or_404(Document, pk=pk)
        serializer = ValidationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        document = validate_registry_object(
            obj=document, actor=request.user, **serializer.validated_data
        )
        return Response(DocumentSerializer(document).data)


class AssignmentListCreateView(ReadOutputMixin, generics.ListCreateAPIView):
    http_method_names = ["get", "post"]
    permission_classes = (RegistryPermission,)
    read_roles = READ_ROLES
    write_roles = ASSIGNMENT_WRITE_ROLES
    read_serializer_class = AssignmentSerializer
    pagination_class = StandardPagination

    def get_queryset(self):
        queryset = assignments_for(self.request.user)
        status_filter = self.request.query_params.get("status", "all")
        if status_filter not in {"active", "ended", "all"}:
            raise ValidationError({"status": ["Choix invalide. Utiliser active, ended ou all."]})
        now = timezone.now()
        if status_filter == "active":
            queryset = queryset.filter(
                starts_at__lte=now,
            ).filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now))
        elif status_filter == "ended":
            queryset = queryset.filter(ends_at__lte=now)
        return queryset

    def get_serializer_class(self):
        if self.request.method == "POST":
            return AssignmentCreateSerializer
        return AssignmentSerializer

    @extend_schema(
        tags=["registry"],
        responses={200: AssignmentSerializer(many=True), **ERROR_RESPONSES},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        tags=["registry"],
        request=AssignmentCreateSerializer,
        responses={201: AssignmentSerializer, **ERROR_RESPONSES},
        description="Affecte un chauffeur actif à un véhicule actif (municipalité uniquement).",
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class AssignmentDetailView(ReadOutputMixin, generics.RetrieveUpdateAPIView):
    permission_classes = (RegistryPermission,)
    read_roles = READ_ROLES
    write_roles = ASSIGNMENT_WRITE_ROLES
    read_serializer_class = AssignmentSerializer
    http_method_names = ["get", "patch"]

    def get_queryset(self):
        if self.request.method in SAFE_METHODS:
            return assignments_for(self.request.user)
        return writable_assignments_for(self.request.user)

    def get_serializer_class(self):
        if self.request.method == "PATCH":
            return AssignmentUpdateSerializer
        return AssignmentSerializer

    @extend_schema(tags=["registry"], responses={200: AssignmentSerializer, **ERROR_RESPONSES})
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        tags=["registry"],
        request=AssignmentUpdateSerializer,
        responses={200: AssignmentSerializer, **ERROR_RESPONSES},
    )
    def patch(self, request, *args, **kwargs):
        return super().partial_update(request, *args, **kwargs)


class IssuedDocumentListView(generics.ListAPIView):
    permission_classes = (RegistryPermission,)
    read_roles = ISSUED_DOCUMENT_READ_ROLES
    write_roles = ()
    serializer_class = IssuedDocumentSerializer
    pagination_class = StandardPagination
    http_method_names = ["get"]

    def get_queryset(self):
        parameters = self.request.query_params
        allowed = {
            "page",
            "page_size",
            "document_type",
            "status",
            "driver_id",
            "vehicle_id",
        }
        unknown = set(parameters) - allowed
        if unknown:
            raise ValidationError(
                {field: ["Filtre non pris en charge."] for field in sorted(unknown)}
            )

        queryset = issued_documents_for(self.request.user)
        document_type = parameters.get("document_type")
        if document_type:
            if document_type not in IssuedDocumentType.values:
                raise ValidationError(
                    {"document_type": ["Type de document inconnu."]}
                )
            queryset = queryset.filter(document_type=document_type)

        document_status = parameters.get("status")
        if document_status:
            statuses = (*IssuedDocumentStatus.values, "EXPIRED")
            if document_status not in statuses:
                raise ValidationError({"status": ["Statut inconnu."]})
            if document_status == "EXPIRED":
                queryset = queryset.filter(
                    status=IssuedDocumentStatus.ISSUED,
                    expires_at__lte=timezone.now(),
                )
            elif document_status == IssuedDocumentStatus.ISSUED:
                queryset = queryset.filter(
                    status=document_status,
                ).filter(
                    Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now())
                )
            else:
                queryset = queryset.filter(status=document_status)

        for field in ("driver_id", "vehicle_id"):
            value = parameters.get(field)
            if value:
                try:
                    target_id = UUID(value)
                except (TypeError, ValueError) as exc:
                    raise ValidationError({field: ["UUID invalide."]}) from exc
                queryset = queryset.filter(**{field[:-3]: target_id})
        return queryset.order_by("-created_at", "id")

    @extend_schema(
        tags=["registry"],
        parameters=[
            OpenApiParameter("document_type", str, OpenApiParameter.QUERY),
            OpenApiParameter("status", str, OpenApiParameter.QUERY),
            OpenApiParameter("driver_id", OpenApiTypes.UUID, OpenApiParameter.QUERY),
            OpenApiParameter("vehicle_id", OpenApiTypes.UUID, OpenApiParameter.QUERY),
        ],
        responses={200: IssuedDocumentSerializer(many=True), **ERROR_RESPONSES},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class IssueIssuedDocumentView(APIView):
    permission_classes = (RegistryPermission,)
    write_roles = MUNICIPAL_WRITE_ROLES
    http_method_names = ["post"]

    @extend_schema(
        tags=["registry"],
        parameters=[
            OpenApiParameter(
                "Idempotency-Key",
                str,
                OpenApiParameter.HEADER,
                required=True,
                description="Clé ASCII visible de 1 à 128 caractères.",
            ),
        ],
        request=IssueIssuedDocumentSerializer,
        responses={
            202: IssuedDocumentSerializer,
            200: IssuedDocumentSerializer,
            **ERROR_RESPONSES,
        },
        description=(
            "Décision explicite d’un agent municipal. L’émission reste un spécimen "
            "non officiel tant que les règles et modèles municipaux ne sont pas approuvés."
        ),
    )
    def post(self, request):
        serializer = IssueIssuedDocumentSerializer(
            data=request.data,
            context={
                "request": request,
                "idempotency_key": request.headers.get("Idempotency-Key"),
            },
        )
        serializer.is_valid(raise_exception=True)
        document, created = serializer.save()
        return Response(
            IssuedDocumentSerializer(document).data,
            status=status.HTTP_202_ACCEPTED if created else status.HTTP_200_OK,
        )


class IssuedDocumentDetailView(APIView):
    permission_classes = (RegistryPermission,)
    read_roles = ISSUED_DOCUMENT_READ_ROLES
    write_roles = ()
    http_method_names = ["get"]

    @extend_schema(
        tags=["registry"],
        responses={200: IssuedDocumentSerializer, **ERROR_RESPONSES},
    )
    def get(self, request, pk):
        document = issued_document_for(user=request.user, document_id=pk)
        if document is None:
            raise NotFound()
        return Response(IssuedDocumentSerializer(document).data)


class IssuedDocumentDownloadView(APIView):
    permission_classes = (RegistryPermission,)
    read_roles = ISSUED_DOCUMENT_READ_ROLES
    write_roles = ()
    http_method_names = ["get"]

    @extend_schema(
        tags=["registry"],
        responses={
            200: OpenApiResponse(
                response=OpenApiTypes.BINARY,
                description="PDF privé, téléchargé en pièce jointe.",
            ),
            **ERROR_RESPONSES,
        },
    )
    def get(self, request, pk):
        document = issued_document_for(user=request.user, document_id=pk)
        if document is None:
            raise NotFound()
        if not document.pdf_file.name:
            raise Conflict("Le document PDF n’est pas encore disponible.")
        try:
            if not document.pdf_file.storage.exists(document.pdf_file.name):
                raise DependencyUnavailable("Le fichier PDF privé est introuvable.")
            file_object = document.pdf_file.open("rb")
        except (OSError, SuspiciousFileOperation) as exc:
            raise DependencyUnavailable("Le stockage PDF est indisponible.") from exc

        response = FileResponse(
            file_object,
            as_attachment=True,
            filename=f"{document.reference_number}.pdf",
            content_type="application/pdf",
        )
        response["Cache-Control"] = "no-store"
        response["Referrer-Policy"] = "no-referrer"
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Security-Policy"] = "sandbox"
        response["Vary"] = "Authorization"
        return response


class IssuedDocumentRevokeView(APIView):
    permission_classes = (RegistryPermission,)
    write_roles = MUNICIPAL_WRITE_ROLES
    http_method_names = ["post"]

    @extend_schema(
        tags=["registry"],
        request=RevokeIssuedDocumentSerializer,
        responses={200: IssuedDocumentSerializer, **ERROR_RESPONSES},
    )
    def post(self, request, pk):
        serializer = RevokeIssuedDocumentSerializer(
            data=request.data,
            context={"request": request, "document_id": pk},
        )
        serializer.is_valid(raise_exception=True)
        document = serializer.save()
        return Response(IssuedDocumentSerializer(document).data)


class IssuedDocumentRenewView(APIView):
    permission_classes = (RegistryPermission,)
    write_roles = MUNICIPAL_WRITE_ROLES
    http_method_names = ["post"]

    @extend_schema(
        tags=["registry"],
        parameters=[
            OpenApiParameter(
                "Idempotency-Key",
                str,
                OpenApiParameter.HEADER,
                required=True,
                description="Clé ASCII visible de 1 à 128 caractères.",
            ),
        ],
        request=None,
        responses={
            202: IssuedDocumentSerializer,
            200: IssuedDocumentSerializer,
            **ERROR_RESPONSES,
        },
        description="Révoque le titre courant et émet son renouvellement en une transaction.",
    )
    def post(self, request, pk):
        serializer = RenewIssuedDocumentSerializer(
            data=request.data,
            context={
                "request": request,
                "document_id": pk,
                "idempotency_key": request.headers.get("Idempotency-Key"),
            },
        )
        serializer.is_valid(raise_exception=True)
        document, created = serializer.save()
        return Response(
            IssuedDocumentSerializer(document).data,
            status=status.HTTP_202_ACCEPTED if created else status.HTTP_200_OK,
        )


class IssuedDocumentVerifyThrottle(SimpleRateThrottle):
    scope = "issued_document_verify"
    rate = "60/hour"

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class IssuedDocumentVerifyView(APIView):
    permission_classes = (RegistryPermission,)
    read_roles = ISSUED_DOCUMENT_VERIFY_ROLES
    write_roles = ()
    throttle_classes = (IssuedDocumentVerifyThrottle,)
    http_method_names = ["get"]

    @extend_schema(
        tags=["registry"],
        responses={
            200: VerifyIssuedDocumentSerializer,
            **ERROR_RESPONSES,
        },
        description=(
            "Vérifie le jeton signé puis l’état actuel en base. "
            "Une réponse de spécimen ne constitue jamais une validation légale."
        ),
    )
    def get(self, request, token):
        response = Response(verify_issued_document(token=token))
        response["Cache-Control"] = "no-store"
        response["Referrer-Policy"] = "no-referrer"
        response["X-Content-Type-Options"] = "nosniff"
        response["Vary"] = "Authorization"
        return response
