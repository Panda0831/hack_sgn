from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("notifications", "0003_authority_report_notifications"),
    ]

    operations = [
        migrations.AlterField(
            model_name="notification",
            name="type",
            field=models.CharField(
                choices=[
                    ("DOCUMENT_VALIDATED", "Document validé"),
                    ("DOCUMENT_REJECTED", "Document refusé"),
                    ("ASSIGNMENT_CREATED", "Affectation créée"),
                    ("INSPECTION_CREATED", "Contrôle effectué"),
                    ("ANOMALY_DETECTED", "Anomalie suspectée"),
                    ("REPORT_READY", "Rapport disponible"),
                    ("DOCUMENT_EXPIRING", "Document proche de l'échéance"),
                    ("USSD_SIMULATION", "Simulation USSD"),
                    ("ISSUED_DOCUMENT_READY", "Document administratif disponible"),
                    ("ISSUED_DOCUMENT_REVOKED", "Document administratif révoqué"),
                    (
                        "ISSUED_DOCUMENT_GENERATION_FAILED",
                        "Échec de génération du document administratif",
                    ),
                    ("AUTHORITY_REPORT_RECEIVED", "Signalement reçu"),
                    ("AUTHORITY_REPORT_UPDATED", "Signalement mis à jour"),
                ],
                max_length=40,
            ),
        ),
    ]
