import django.db.models.functions.text
from django.db import migrations, models


def check_existing_plates(apps, schema_editor):
    vehicles = apps.get_model("registry", "Vehicle")
    key = models.Func(
        django.db.models.functions.text.Upper("registration_number"),
        models.Value("[^A-Z0-9]"), models.Value(""), models.Value("g"),
        function="REGEXP_REPLACE", output_field=models.CharField(),
    )
    duplicates = (vehicles.objects.using(schema_editor.connection.alias)
                  .annotate(normalized=key).values("normalized")
                  .annotate(total=models.Count("pk")).filter(total__gt=1))
    if duplicates.exists():
        raise RuntimeError(
            "Des plaques équivalentes existent. Résoudre les doublons via "
            "registry.services.find_duplicate_records avant de relancer migrate."
        )


class Migration(migrations.Migration):

    dependencies = [
        ('registry', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(check_existing_plates, migrations.RunPython.noop),
        migrations.AddField(
            model_name='driver',
            name='first_name',
            field=models.CharField(blank=True, default='', max_length=150),
        ),
        migrations.AddField(
            model_name='driver',
            name='last_name',
            field=models.CharField(blank=True, default='', max_length=150),
        ),
        migrations.AddField(
            model_name='driver',
            name='phone',
            field=models.CharField(blank=True, default='', max_length=32),
        ),
        migrations.AddField(
            model_name='owner',
            name='first_name',
            field=models.CharField(blank=True, default='', max_length=150),
        ),
        migrations.AddField(
            model_name='owner',
            name='last_name',
            field=models.CharField(blank=True, default='', max_length=150),
        ),
        migrations.AddField(
            model_name='owner',
            name='phone',
            field=models.CharField(blank=True, default='', max_length=32),
        ),
        migrations.AddConstraint(
            model_name='vehicle',
            constraint=models.UniqueConstraint(models.Func(django.db.models.functions.text.Upper('registration_number'), models.Value('[^A-Z0-9]'), models.Value(''), models.Value('g'), function='REGEXP_REPLACE', output_field=models.CharField()), name='registry_vehicle_plate_normalized_unique'),
        ),
    ]
