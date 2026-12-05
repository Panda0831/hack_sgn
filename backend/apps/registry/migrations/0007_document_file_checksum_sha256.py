from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("registry", "0006_issueddocument_renewed_from"),
    ]

    operations = [
        migrations.AddField(
            model_name="document",
            name="file_checksum_sha256",
            field=models.CharField(
                blank=True,
                db_index=True,
                default="",
                max_length=64,
            ),
        ),
    ]
