from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import serializers, status
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.accounts.permissions import IsCurrentUser
from apps.accounts.serializers import (
    AccountSerializer,
    LoginSerializer,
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
        responses={201: AccountSerializer, 400: ErrorSerializer},
        description="Inscrit un propriétaire ou un chauffeur. L’e-mail est unique et normalisé.",
    )
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = serializer.save()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict) from exc
        return Response(AccountSerializer(user).data, status=status.HTTP_201_CREATED)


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
