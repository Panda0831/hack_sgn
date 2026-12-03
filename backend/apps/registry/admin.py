from django.contrib import admin

from apps.registry.models import (
    Assignment,
    Document,
    Driver,
    Owner,
    ValidationAudit,
    Vehicle,
)


@admin.register(Owner)
class OwnerAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("user__email",)
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(Driver)
class DriverAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("user__email",)
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ("registration_number", "type", "owner", "status", "created_at")
    list_filter = ("status", "type")
    search_fields = ("registration_number", "owner__user__email")
    readonly_fields = ("id", "created_at", "updated_at", "photo_name")
    exclude = ("photo",)

    @admin.display(description="Photo")
    def photo_name(self, obj):
        return obj.photo.name or "—"


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("id", "type", "target", "status", "expires_on", "created_at")
    list_filter = ("status", "type")
    search_fields = ("id", "vehicle__registration_number", "driver__user__email")
    readonly_fields = ("id", "created_at", "updated_at", "file_name")
    exclude = ("file",)

    @admin.display(description="Cible")
    def target(self, obj):
        return obj.vehicle or obj.driver

    @admin.display(description="Fichier")
    def file_name(self, obj):
        return obj.file.name or "—"

    def has_add_permission(self, request):
        return False


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ("id", "vehicle", "driver", "starts_at", "ends_at")
    list_filter = ("vehicle__type",)
    search_fields = ("vehicle__registration_number", "driver__user__email")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(ValidationAudit)
class ValidationAuditAdmin(admin.ModelAdmin):
    list_display = ("entity_type", "entity_id", "decision", "actor", "created_at")
    list_filter = ("entity_type", "decision")
    search_fields = ("entity_id", "actor__email")
    readonly_fields = (
        "id",
        "entity_type",
        "entity_id",
        "decision",
        "reason",
        "actor",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
