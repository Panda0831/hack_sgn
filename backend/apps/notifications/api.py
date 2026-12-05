from django.db import transaction
from django.http import Http404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import UserRole
from apps.notifications.selectors import notification_for, notifications_for
from apps.notifications.serializers import (
    NotificationQuerySerializer,
    NotificationSerializer,
    ReadAllSerializer,
    UnreadCountSerializer,
    UssdExpirySimulationRequestSerializer,
    UssdExpirySimulationResponseSerializer,
)
from apps.notifications.services import simulate_ussd_expiry_reminder


class AdminRolePermission(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user.is_authenticated
            and request.user.is_active
            and request.user.role == UserRole.ADMIN
        )


class NotificationListView(generics.ListAPIView):
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        query = NotificationQuerySerializer(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        queryset = notifications_for(recipient=self.request.user)
        if query.validated_data.get("unread"):
            queryset = queryset.filter(read_at__isnull=True)
        return queryset


class NotificationUnreadCountView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=UnreadCountSerializer)
    def get(self, request):
        count = notifications_for(recipient=request.user).filter(
            read_at__isnull=True
        ).count()
        return Response({"count": count})


class NotificationReadView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer

    @extend_schema(responses=NotificationSerializer)
    @transaction.atomic
    def post(self, request, pk):
        notification = notification_for(
            recipient=request.user,
            notification_id=pk,
            lock=True,
        )
        if notification is None:
            raise Http404
        if notification.read_at is None:
            notification.read_at = timezone.now()
            notification.save(update_fields=("read_at",))
        return Response(NotificationSerializer(notification).data)


class NotificationReadAllView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ReadAllSerializer

    @extend_schema(responses=ReadAllSerializer)
    @transaction.atomic
    def post(self, request):
        updated_count = notifications_for(recipient=request.user).filter(
            read_at__isnull=True
        ).update(read_at=timezone.now())
        return Response({"updated_count": updated_count}, status=status.HTTP_200_OK)


class UssdExpirySimulationView(APIView):
    permission_classes = (AdminRolePermission,)
    http_method_names = ["post"]

    @extend_schema(
        tags=["notifications"],
        request=UssdExpirySimulationRequestSerializer,
        responses={200: UssdExpirySimulationResponseSerializer},
        description=(
            "Simule un rappel USSD en créant une notification interne. "
            "Aucun opérateur n’est contacté et aucune date de document n’est modifiée."
        ),
    )
    @transaction.atomic
    def post(self, request):
        serializer = UssdExpirySimulationRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = simulate_ussd_expiry_reminder(**serializer.validated_data)
        return Response(UssdExpirySimulationResponseSerializer(result).data)
