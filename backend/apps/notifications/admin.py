from django.contrib import admin

from apps.notifications.models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("id", "recipient", "type", "created_at", "read_at")
    list_filter = ("type", "read_at")
    readonly_fields = (
        "id",
        "recipient",
        "type",
        "message",
        "reference_id",
        "deduplication_key",
        "created_at",
        "read_at",
    )
    search_fields = ("recipient__email", "deduplication_key")
