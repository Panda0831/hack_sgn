from django.db import DatabaseError, connection
from drf_spectacular.utils import OpenApiResponse, extend_schema
from drf_spectacular.views import SpectacularJSONAPIView, SpectacularSwaggerView
from rest_framework import serializers
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from apps.core.errors import DependencyUnavailable


class HealthSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["ok"])
    database = serializers.ChoiceField(choices=["ok"])


class ErrorSerializer(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()
    details = serializers.DictField()


class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    http_method_names = ["get"]

    @extend_schema(
        description="Vérifie que la base configurée répond et que PostGIS est disponible.",
        responses={200: HealthSerializer, 503: ErrorSerializer},
        tags=["core"],
    )
    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT PostGIS_Version()")
                cursor.fetchone()
        except DatabaseError as exc:
            raise DependencyUnavailable() from exc
        return Response({"status": "ok", "database": "ok"})


class TeamSchemaView(SpectacularJSONAPIView):
    permission_classes = [IsAdminUser]
    authentication_classes = [JWTAuthentication, SessionAuthentication]
    http_method_names = ["get"]

    @extend_schema(
        description="Schéma JSON OpenAPI pour les membres de l’équipe (is_staff).",
        responses={
            200: OpenApiResponse(
                response={"type": "object", "additionalProperties": True},
                description="Document OpenAPI 3.0.3 complet",
            ),
            401: ErrorSerializer,
            403: ErrorSerializer,
        },
        tags=["core"],
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class TeamSwaggerView(SpectacularSwaggerView):
    permission_classes = [IsAdminUser]
    authentication_classes = [JWTAuthentication, SessionAuthentication]
    url_name = "core_api:schema"
