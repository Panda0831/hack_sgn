from apps.notifications.models import Notification


def notifications_for(*, recipient):
    return Notification.objects.filter(recipient=recipient).order_by(
        "-created_at", "id"
    )


def notification_for(*, recipient, notification_id, lock=False):
    queryset = Notification.objects.filter(
        recipient=recipient,
        pk=notification_id,
    )
    if lock:
        queryset = queryset.select_for_update()
    return queryset.first()
