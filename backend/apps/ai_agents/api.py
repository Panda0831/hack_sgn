from django.http import Http404
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import generics, status
from rest_framework import serializers as rest_serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import UserRole
from apps.accounts.selectors import get_user_role
from apps.ai_agents import selectors, services
from apps.ai_agents.models import AgentName
from apps.ai_agents.permissions import AI_AGENT_ROLES, AIAgentPermission
from apps.ai_agents.provider import AIServiceError
from apps.ai_agents.serializers import (
    AgentRunSerializer,
    DocumentQuerySerializer,
    FraudAgentRunSerializer,
    MobilityQuerySerializer,
    PaginatedAgentRunsSerializer,
    QuestionSerializer,
    QuotaSerializer,
    ReferenceQuerySerializer,
    ReportSerializer,
)
from apps.ai_agents.tasks import generate_report
from apps.core.api import ErrorSerializer
from apps.core.errors import DependencyUnavailable
from apps.core.pagination import StandardPagination

ERROR_RESPONSES = {
    400: ErrorSerializer,
    401: ErrorSerializer,
    403: ErrorSerializer,
    404: ErrorSerializer,
    405: ErrorSerializer,
    503: ErrorSerializer,
}

AI_PROVIDER_MESSAGES = {
    "GEMINI_INVALID_REQUEST": "Google refuse le format de la requête Gemini. Vérifiez le modèle et la configuration IA.",
    "GEMINI_AUTHENTICATION": "Google refuse la clé Gemini. Vérifiez GEMINI_KEY et remplacez toute clé révoquée.",
    "GEMINI_PERMISSION_DENIED": "Cette clé n’a pas accès à l’API Gemini ou au modèle configuré.",
    "GEMINI_MODEL_NOT_FOUND": "Le modèle Gemini configuré est introuvable ou indisponible pour cette clé.",
    "GEMINI_QUOTA": "Le quota Gemini est épuisé ou indisponible pour ce projet.",
    "GEMINI_TIMEOUT": "Gemini ne répond pas pour le moment. Réessayez dans quelques instants.",
    "GEMINI_REQUEST_FAILED": "Gemini a refusé la requête. Vérifiez les paramètres de l’API et du modèle.",
    "GEMINI_UNAVAILABLE": "La configuration Gemini est incomplète.",
    "GEMINI_INVALID_RESPONSE": "Gemini a renvoyé une réponse que l’application ne peut pas exploiter.",
}


def _run_sync(request, *, agent, serializer_class):
    serializer = serializer_class(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        run = services.run_synchronous_agent(
            actor=request.user,
            agent=agent,
            payload=serializer.validated_data,
        )
    except DependencyUnavailable as error:
        provider_error = error.__cause__
        if not isinstance(provider_error, AIServiceError):
            raise
        code = provider_error.failure_code
        return Response(
            {
                "code": code,
                "message": AI_PROVIDER_MESSAGES.get(
                    code,
                    "Le service Gemini est indisponible.",
                ),
                "details": {},
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    response_serializer = (
        FraudAgentRunSerializer if agent == AgentName.FRAUD else AgentRunSerializer
    )
    return Response(response_serializer(run).data, status=status.HTTP_200_OK)


class AgentChatView(APIView):
    permission_classes = (AIAgentPermission,)
    http_method_names = ["post"]

    @extend_schema(
        tags=["ai_agents"],
        request=QuestionSerializer,
        responses={200: AgentRunSerializer, **ERROR_RESPONSES},
        description="Assistant municipal avec outils agrégés en lecture seule.",
    )
    def post(self, request):
        return _run_sync(
            request,
            agent=AgentName.ASSISTANT,
            serializer_class=QuestionSerializer,
        )


class AgentVerifyView(APIView):
    permission_classes = (AIAgentPermission,)
    http_method_names = ["post"]

    @extend_schema(
        tags=["ai_agents"],
        request=DocumentQuerySerializer,
        responses={200: AgentRunSerializer, **ERROR_RESPONSES},
        description=(
            "Analyse les métadonnées d'un document ou d'un dossier chauffeur/véhicule "
            "sans lire les fichiers ni modifier les dossiers."
        ),
    )
    def post(self, request):
        return _run_sync(
            request,
            agent=AgentName.VERIFY,
            serializer_class=DocumentQuerySerializer,
        )


class AgentFraudView(APIView):
    permission_classes = (AIAgentPermission,)
    http_method_names = ["post"]
    allowed_roles = (*AI_AGENT_ROLES, UserRole.POLICE)

    @extend_schema(
        tags=["ai_agents"],
        request=ReferenceQuerySerializer,
        responses={200: FraudAgentRunSerializer, **ERROR_RESPONSES},
        description="Explique des indices déterministes sans déclarer une fraude.",
    )
    def post(self, request):
        serializer = ReferenceQuerySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if get_user_role(request.user) == UserRole.POLICE and not (
            "vehicle_token" in serializer.validated_data
            and "driver_token" in serializer.validated_data
        ):
            raise PermissionDenied("La police ne peut analyser que les QR scannés.")
        run = services.run_synchronous_agent(
            actor=request.user,
            agent=AgentName.FRAUD,
            payload=serializer.validated_data,
        )
        return Response(FraudAgentRunSerializer(run).data, status=status.HTTP_200_OK)


class AgentMobilityView(APIView):
    permission_classes = (AIAgentPermission,)
    http_method_names = ["post"]

    @extend_schema(
        tags=["ai_agents"],
        request=inline_serializer(
            name="MobilityQuery",
            fields={
                "from": rest_serializers.DateField(),
                "to": rest_serializers.DateField(),
                "zone": rest_serializers.CharField(
                    required=False,
                    allow_blank=False,
                    max_length=120,
                ),
            },
        ),
        responses={200: AgentRunSerializer, **ERROR_RESPONSES},
        description="Interprète les comptages observés sur la période et zone.",
    )
    def post(self, request):
        return _run_sync(
            request,
            agent=AgentName.PULSE,
            serializer_class=MobilityQuerySerializer,
        )


class AgentAdviceView(APIView):
    permission_classes = (AIAgentPermission,)
    http_method_names = ["post"]

    @extend_schema(
        tags=["ai_agents"],
        request=QuotaSerializer,
        responses={200: AgentRunSerializer, **ERROR_RESPONSES},
        description="Explique une simulation arithmétique déterministe de quota.",
    )
    def post(self, request):
        return _run_sync(
            request,
            agent=AgentName.ADVISOR,
            serializer_class=QuotaSerializer,
        )


class AgentReportView(APIView):
    permission_classes = (AIAgentPermission,)
    http_method_names = ["post"]

    @extend_schema(
        tags=["ai_agents"],
        request=inline_serializer(
            name="Report",
            fields={
                "question": rest_serializers.CharField(
                    min_length=1,
                    max_length=2000,
                    trim_whitespace=True,
                ),
                "from": rest_serializers.DateField(),
                "to": rest_serializers.DateField(),
            },
        ),
        responses={202: AgentRunSerializer, **ERROR_RESPONSES},
        description="Place un rapport Analytics dans la file Celery.",
    )
    def post(self, request):
        serializer = ReportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        run = services.queue_report(
            actor=request.user,
            payload=serializer.validated_data,
            task=generate_report,
        )
        return Response(AgentRunSerializer(run).data, status=status.HTTP_202_ACCEPTED)


class AgentHistoryListView(generics.ListAPIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = AgentRunSerializer
    pagination_class = StandardPagination
    http_method_names = ["get", "head", "options"]

    @extend_schema(
        tags=["ai_agents"],
        responses={200: PaginatedAgentRunsSerializer, **ERROR_RESPONSES},
        description="Historique privé des exécutions créées par l'utilisateur.",
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        return selectors.runs_for(author=self.request.user)


class AgentHistoryDetailView(APIView):
    permission_classes = (IsAuthenticated,)
    http_method_names = ["get", "head", "options"]

    @extend_schema(
        tags=["ai_agents"],
        responses={200: AgentRunSerializer, **ERROR_RESPONSES},
        description="Détail d'une exécution appartenant à l'utilisateur courant.",
    )
    def get(self, request, pk):
        run = selectors.run_for(author=request.user, run_id=pk)
        if run is None:
            raise Http404
        return Response(AgentRunSerializer(run).data)
