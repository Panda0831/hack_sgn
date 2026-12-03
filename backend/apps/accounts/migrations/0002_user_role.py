from django.db import migrations, models


def assign_admin_role(apps, schema_editor):
    users = apps.get_model("accounts", "User").objects.using(schema_editor.connection.alias)
    users.filter(is_superuser=True).update(role="ADMIN")


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0001_initial'),
        ('auth', '0012_alter_user_first_name_max_length'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='role',
            field=models.CharField(choices=[('OWNER', 'Propriétaire'), ('DRIVER', 'Chauffeur'), ('MUNICIPAL_AGENT', 'Agent municipal'), ('POLICE', 'Agent de contrôle'), ('DECISION_MAKER', 'Décideur municipal'), ('ADMIN', 'Administrateur')], default='OWNER', max_length=16),
        ),
        migrations.RunPython(assign_admin_role, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name='user',
            constraint=models.CheckConstraint(condition=models.Q(('role__in', ['OWNER', 'DRIVER', 'MUNICIPAL_AGENT', 'POLICE', 'DECISION_MAKER', 'ADMIN'])), name='accounts_role_valid'),
        ),
    ]
