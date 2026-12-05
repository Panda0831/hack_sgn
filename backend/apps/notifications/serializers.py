from rest_framework import serializers

from apps.notifications.models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = (
            "id",
            "type",
            "message",
            "reference_id",
            "created_at",
            "read_at",
        )
        read_only_fields = fields


class NotificationQuerySerializer(serializers.Serializer):
    unread = serializers.BooleanField(required=False)


class UnreadCountSerializer(serializers.Serializer):
    count = serializers.IntegerField(min_value=0)


class ReadAllSerializer(serializers.Serializer):
    updated_count = serializers.IntegerField(min_value=0)


class UssdExpirySimulationRequestSerializer(serializers.Serializer):
    document_id = serializers.UUIDField()
    days_until_expiry = serializers.ChoiceField(choices=(30, 7, 1, 0))


class UssdExpirySimulationResponseSerializer(serializers.Serializer):
    notification = NotificationSerializer()
    recipient_name = serializers.CharField()
    phone_number = serializers.CharField(allow_blank=True)
    document_label = serializers.CharField()
    expires_on = serializers.DateField()
    days_until_expiry = serializers.IntegerField()
