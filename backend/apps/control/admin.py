from django.contrib import admin

from apps.control.models import Inspection, QRCode


@admin.register(QRCode)
class QRCodeAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "subject_type",
        "vehicle",
        "driver",
        "kid",
        "issued_at",
        "revoked_at",
    )
    list_filter = ("subject_type", "kid", "revoked_at")
    search_fields = ("id", "vehicle__registration_number", "driver__user__email")
    readonly_fields = (
        "id",
        "subject_type",
        "vehicle",
        "driver",
        "token",
        "kid",
        "issued_at",
        "issued_by",
        "revoked_at",
        "revoked_by",
        "revocation_reason",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Inspection)
class InspectionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "client_id",
        "agent",
        "inspected_at",
        "result",
        "vehicle",
        "driver",
    )
    list_filter = ("result", "inspected_at")
    search_fields = ("id", "client_id", "agent__email")
    readonly_fields = (
        "id",
        "client_id",
        "vehicle",
        "driver",
        "vehicle_qr_id",
        "driver_qr_id",
        "agent",
        "inspected_at",
        "location",
        "result",
        "reason_codes",
        "payload_hash",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
