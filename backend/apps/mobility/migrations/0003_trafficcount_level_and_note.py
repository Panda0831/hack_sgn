from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [
        ("mobility", "0002_trafficcount_zone_and_more"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="trafficcount",
            name="mobility_traffic_duration_valid",
        ),
        migrations.AlterField(
            model_name="trafficcount",
            name="duration_minutes",
            field=models.PositiveSmallIntegerField(
                blank=True,
                choices=[(5, "5 minutes"), (10, "10 minutes"), (15, "15 minutes")],
                null=True,
            ),
        ),
        migrations.AddConstraint(
            model_name="trafficcount",
            constraint=models.CheckConstraint(
                condition=Q(
                    ("duration_minutes__isnull", True),
                    ("duration_minutes__in", [5, 10, 15]),
                    _connector="OR",
                ),
                name="mobility_traffic_duration_valid",
            ),
        ),
        migrations.AddField(
            model_name="trafficcount",
            name="traffic_level",
            field=models.CharField(
                blank=True,
                choices=[
                    ("FLUID", "Fluide"),
                    ("NORMAL", "Normal"),
                    ("DENSE", "Dense"),
                    ("BLOCKED", "Bloqué"),
                ],
                default="",
                max_length=8,
            ),
        ),
        migrations.AddField(
            model_name="trafficcount",
            name="note",
            field=models.CharField(blank=True, default="", max_length=280),
        ),
    ]
