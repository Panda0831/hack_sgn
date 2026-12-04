import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("control", "0002_authorityreport_authorityreportaudit_and_more"),
        ("registry", "0007_document_file_checksum_sha256"),
    ]

    operations = [
        migrations.AddField(
            model_name="authorityreport",
            name="context_vehicle",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="context_authority_reports",
                to="registry.vehicle",
            ),
        ),
        migrations.AddField(
            model_name="authorityreport",
            name="context_driver",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="context_authority_reports",
                to="registry.driver",
            ),
        ),
        migrations.AddField(
            model_name="authorityreport",
            name="observed_at",
            field=models.DateTimeField(default=django.utils.timezone.now),
        ),
        migrations.AddField(
            model_name="authorityreport",
            name="fraud_analysis_status",
            field=models.CharField(
                choices=[
                    ("PENDING", "En attente"),
                    ("RUNNING", "En cours"),
                    ("READY", "Disponible"),
                    ("UNAVAILABLE", "Indisponible"),
                    ("FAILED", "Échec"),
                ],
                default="UNAVAILABLE",
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="authorityreport",
            name="fraud_severity",
            field=models.CharField(
                choices=[
                    ("NONE", "Aucun indice"),
                    ("LOW", "Faible"),
                    ("MEDIUM", "Modéré"),
                    ("HIGH", "Élevé"),
                    ("CRITICAL", "Très élevé"),
                ],
                default="NONE",
                max_length=8,
            ),
        ),
        migrations.AddField(
            model_name="authorityreport",
            name="fraud_analysis",
            field=models.JSONField(default=dict),
        ),
    ]
