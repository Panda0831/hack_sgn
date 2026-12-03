from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import UserRole
from apps.core.api import ErrorSerializer
from apps.core.pagination import StandardPagination
from apps.registry.models import Document, Driver, Owner, Vehicle
from apps.registry.permissions import RegistryPermission
from apps.registry.selectors import (
    assignments_for,
    documents_for,
    drivers_for,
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
    DocumentCreateSerializer,
    DocumentSerializer,
    DocumentUpdateSerializer,
    DriverCreateSerializer,
    DriverSerializer,
    OwnerCreateSerializer,
    OwnerSerializer,
    ProfileUpdateSerializer,
    ValidationSerializer,
    VehicleCreateSerializer,
    VehicleSerializer,
    VehicleUpdateSerializer,
)
from apps.registry.services import validate_registry_object

READ_ROLES = (
    UserRole.OWNER,
    UserRole.DRIVER,
    UserRole.MUNICIPAL_AGENT,
    UserRole.DECISION_MAKER,
    UserRole.ADMIN,
)
MUNICIPAL_WRITE_ROLES = (UserRole.MUNICIPAL_AGENT, UserRole.ADMIN)
ERROR_RESPONSES = {
    400: ErrorSerializer,
    401: ErrorSerializer,
    403: ErrorSerializer,
    404: ErrorSerializer,
    409: ErrorSerializer,
}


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
    write_roles = (UserRole.OWNER,)
    read_serializer_class = OwnerSerializer
    pagination_class = StandardPagination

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
        description="Crée le profil propriétaire du compte courant.",
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class OwnerDetailView(ReadOutputMixin, generics.RetrieveUpdateAPIView):
    permission_classes = (RegistryPermission,)
    read_roles = READ_ROLES
    write_roles = (UserRole.OWNER,)
    read_serializer_class = OwnerSerializer
    http_method_names = ["get", "patch"]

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


class DriverListCreateView(ReadOutputMixin, generics.ListCreateAPIView):
    http_method_names = ["get", "post"]
    permission_classes = (RegistryPermission,)
    read_roles = READ_ROLES
    write_roles = (UserRole.DRIVER,)
    read_serializer_class = DriverSerializer
    pagination_class = StandardPagination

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
        description="Crée le profil chauffeur du compte courant.",
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class DriverDetailView(ReadOutputMixin, generics.RetrieveUpdateAPIView):
    permission_classes = (RegistryPermission,)
    read_roles = READ_ROLES
    write_roles = (UserRole.DRIVER,)
    read_serializer_class = DriverSerializer
    http_method_names = ["get", "patch"]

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


class VehicleListCreateView(ReadOutputMixin, generics.ListCreateAPIView):
    http_method_names = ["get", "post"]
    permission_classes = (RegistryPermission,)
    read_roles = READ_ROLES
    write_roles = (UserRole.OWNER,)
    read_serializer_class = VehicleSerializer
    pagination_class = StandardPagination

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
        description="Déclare un véhicule pour le profil propriétaire courant.",
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class VehicleDetailView(ReadOutputMixin, generics.RetrieveUpdateAPIView):
    permission_classes = (RegistryPermission,)
    read_roles = READ_ROLES
    write_roles = (UserRole.OWNER, *MUNICIPAL_WRITE_ROLES)
    read_serializer_class = VehicleSerializer
    http_method_names = ["get", "patch"]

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


class DocumentListCreateView(ReadOutputMixin, generics.ListCreateAPIView):
    http_method_names = ["get", "post"]
    permission_classes = (RegistryPermission,)
    read_roles = READ_ROLES
    write_roles = (
        UserRole.OWNER,
        UserRole.DRIVER,
        *MUNICIPAL_WRITE_ROLES,
    )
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
    write_roles = (
        UserRole.OWNER,
        UserRole.DRIVER,
        *MUNICIPAL_WRITE_ROLES,
    )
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
    write_roles = (UserRole.OWNER, *MUNICIPAL_WRITE_ROLES)
    read_serializer_class = AssignmentSerializer
    pagination_class = StandardPagination

    def get_queryset(self):
        return assignments_for(self.request.user)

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
        description="Associe un chauffeur actif à un véhicule actif.",
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class AssignmentDetailView(ReadOutputMixin, generics.RetrieveUpdateAPIView):
    permission_classes = (RegistryPermission,)
    read_roles = READ_ROLES
    write_roles = (
        UserRole.OWNER,
        UserRole.DRIVER,
        *MUNICIPAL_WRITE_ROLES,
    )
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
