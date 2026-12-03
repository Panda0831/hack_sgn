import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower


class UserRole(models.TextChoices):
    OWNER = "OWNER", "Propriétaire"
    DRIVER = "DRIVER", "Chauffeur"
    MUNICIPAL_AGENT = "MUNICIPAL_AGENT", "Agent municipal"
    POLICE = "POLICE", "Agent de contrôle"
    DECISION_MAKER = "DECISION_MAKER", "Décideur municipal"
    ADMIN = "ADMIN", "Administrateur"


class User(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=16, choices=UserRole, default=UserRole.OWNER)

    class Meta(AbstractUser.Meta):
        constraints = [
            models.CheckConstraint(condition=models.Q(role__in=UserRole.values), name="accounts_role_valid"),
            models.UniqueConstraint(Lower("email"), name="accounts_email_ci_unique"),
            models.CheckConstraint(condition=~models.Q(email=""), name="accounts_email_present"),
        ]

    def clean(self):
        super().clean()
        self.email = self.email.strip().lower()

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        if self.is_superuser and self.role != UserRole.ADMIN:
            self.role = UserRole.ADMIN
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = {*kwargs["update_fields"], "role"}
        super().save(*args, **kwargs)
