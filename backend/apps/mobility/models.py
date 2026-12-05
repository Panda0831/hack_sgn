import uuid

from django.conf import settings
from django.contrib.gis.db import models as gis_models
from django.db import models
from django.db.models import F, Q


class TrafficDuration(models.IntegerChoices):
    FIVE = 5, "5 minutes"
    TEN = 10, "10 minutes"
    FIFTEEN = 15, "15 minutes"


class TrafficLevel(models.TextChoices):
    FLUID = "FLUID", "Fluide"
    NORMAL = "NORMAL", "Normal"
    DENSE = "DENSE", "Dense"
    BLOCKED = "BLOCKED", "Bloqué"


class Shift(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    assignment = models.ForeignKey(
        "registry.Assignment",
        on_delete=models.PROTECT,
        related_name="shifts",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_shifts",
    )
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    overlap_detected = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-started_at", "id")
        constraints = [
            models.CheckConstraint(
                condition=Q(ended_at__isnull=True) | Q(ended_at__gt=F("started_at")),
                name="mobility_shift_period_valid",
            ),
        ]
        indexes = [
            models.Index(
                fields=["assignment", "started_at"],
                name="mob_shift_assign_start_idx",
            ),
            models.Index(fields=["started_at"], name="mobility_shift_start_idx"),
        ]


class TrafficCount(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agent = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="traffic_counts",
    )
    started_at = models.DateTimeField()
    duration_minutes = models.PositiveSmallIntegerField(
        choices=TrafficDuration,
        null=True,
        blank=True,
    )
    tuk_count = models.PositiveIntegerField()
    cyclo_count = models.PositiveIntegerField()
    traffic_level = models.CharField(
        max_length=8,
        choices=TrafficLevel.choices,
        blank=True,
        default="",
    )
    note = models.CharField(max_length=280, blank=True, default="")
    zone = models.CharField(max_length=120, blank=True, default="")
    location = gis_models.PointField(srid=4326)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-started_at", "id")
        constraints = [
            models.CheckConstraint(
                condition=Q(duration_minutes__isnull=True)
                | Q(duration_minutes__in=TrafficDuration.values),
                name="mobility_traffic_duration_valid",
            ),
            models.CheckConstraint(
                condition=Q(tuk_count__gte=0) & Q(cyclo_count__gte=0),
                name="mobility_traffic_counts_nonnegative",
            ),
        ]
        indexes = [
            models.Index(
                fields=["agent", "started_at"],
                name="mob_traffic_agent_start_idx",
            ),
            models.Index(
                fields=["zone", "started_at"],
                name="mob_traffic_zone_start_idx",
            ),
            models.Index(fields=["started_at"], name="mobility_traffic_start_idx"),
        ]
