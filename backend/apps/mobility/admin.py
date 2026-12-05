from django.contrib import admin

from apps.mobility.models import Shift, TrafficCount


@admin.register(Shift)
class ShiftAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "assignment",
        "started_at",
        "ended_at",
        "overlap_detected",
        "created_by",
    )
    list_filter = ("overlap_detected", "started_at")
    search_fields = (
        "id",
        "assignment__vehicle__registration_number",
        "assignment__driver__user__email",
    )
    readonly_fields = (
        "id",
        "assignment",
        "created_by",
        "started_at",
        "ended_at",
        "overlap_detected",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TrafficCount)
class TrafficCountAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "agent",
        "started_at",
        "traffic_summary",
        "duration_minutes",
        "zone",
    )
    list_filter = ("traffic_level", "duration_minutes", "zone", "started_at")
    search_fields = ("id", "agent__email")
    readonly_fields = (
        "id",
        "agent",
        "started_at",
        "duration_minutes",
        "tuk_count",
        "cyclo_count",
        "traffic_level",
        "note",
        "zone",
        "location",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    @admin.display(description="Trafic")
    def traffic_summary(self, obj):
        if obj.traffic_level:
            return obj.get_traffic_level_display()
        return f"{obj.tuk_count} tuk-tuk · {obj.cyclo_count} cyclo"

    def has_delete_permission(self, request, obj=None):
        return False
