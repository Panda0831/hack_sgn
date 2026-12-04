from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import generics, serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.accounts.models import User, UserRole
from apps.accounts.permissions import IsAdminAccount, IsCurrentUser
from apps.accounts.serializers import (
    AccountSerializer,
    AdminUserSerializer,
    LoginSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetDetailSerializer,
    PasswordResetRequestSerializer,
    RefreshSerializer,
    RegisterSerializer,
    TokenPairSerializer,
)
from apps.accounts.throttles import LoginThrottle
from apps.core.api import ErrorSerializer


class RegisterView(APIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)
    parser_classes = (JSONParser,)
    http_method_names = ["post"]

    @extend_schema(
        tags=["accounts"], request=RegisterSerializer,
        responses={403: ErrorSerializer},
        description="Route retirée : les comptes existants peuvent se connecter, les profils sont créés par la municipalité.",
    )
    def post(self, request):
        raise PermissionDenied("L'inscription publique est désactivée.")


@extend_schema_view(post=extend_schema(
    tags=["accounts"], request=LoginSerializer,
    responses={200: TokenPairSerializer, 400: ErrorSerializer, 401: ErrorSerializer,
               429: ErrorSerializer, 503: ErrorSerializer},
    description="Connexion par e-mail. Dix requêtes par minute et par adresse réseau directe.",
))
class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
    throttle_classes = (LoginThrottle,)
    parser_classes = (JSONParser,)
    http_method_names = ["post"]


@extend_schema_view(post=extend_schema(
    tags=["accounts"], request=RefreshSerializer,
    responses={200: TokenPairSerializer, 400: ErrorSerializer, 401: ErrorSerializer},
    description="Renouvelle la paire JWT et invalide le refresh consommé.",
))
class RefreshView(TokenRefreshView):
    serializer_class = RefreshSerializer
    parser_classes = (JSONParser,)
    http_method_names = ["post"]


class MeView(APIView):
    permission_classes = (IsCurrentUser,)
    http_method_names = ["get"]

    @extend_schema(
        tags=["accounts"], responses={200: AccountSerializer, 401: ErrorSerializer},
        description="Renvoie uniquement le compte identifié par le jeton d’accès Bearer.",
    )
    def get(self, request):
        self.check_object_permissions(request, request.user)
        return Response(AccountSerializer(request.user).data)


class PasswordResetRequestView(APIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)
    parser_classes = (JSONParser,)
    http_method_names = ["post"]

    @extend_schema(
        tags=["accounts"],
        request=PasswordResetRequestSerializer,
        responses={200: PasswordResetDetailSerializer},
    )
    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(serializer.save(), status=200)


class PasswordResetConfirmView(APIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)
    parser_classes = (JSONParser,)
    http_method_names = ["post"]

    @extend_schema(
        tags=["accounts"],
        request=PasswordResetConfirmSerializer,
        responses={200: PasswordResetDetailSerializer, 400: ErrorSerializer},
    )
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(serializer.save(), status=200)


class AdminUserListCreateView(generics.ListCreateAPIView):
    serializer_class = AdminUserSerializer
    permission_classes = (IsAdminAccount,)

    def get_queryset(self):
        queryset = User.objects.filter(role=UserRole.ADMIN).order_by("-date_joined")
        search = self.request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(email__icontains=search)
        status_filter = self.request.query_params.get("status")
        if status_filter == "active":
            queryset = queryset.filter(is_active=True)
        elif status_filter == "inactive":
            queryset = queryset.filter(is_active=False)
        return queryset


class AdminUserDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = AdminUserSerializer
    permission_classes = (IsAdminAccount,)

    def get_queryset(self):
        return User.objects.filter(role=UserRole.ADMIN)

    def perform_destroy(self, instance):
        if instance.pk == self.request.user.pk:
            raise serializers.ValidationError({"detail": "Vous ne pouvez pas supprimer votre propre compte."})
        instance.delete()
