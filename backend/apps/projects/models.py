import re

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils.text import slugify


class Project(models.Model):
    """Modèle de démonstration : remplace-le par ton idée en 5 minutes."""

    class Status(models.TextChoices):
        IDEA = "idea", "Idée"
        BUILDING = "building", "En cours"
        SHIPPED = "shipped", "Livré"

    class Accent(models.TextChoices):
        LIME = "lime", "Citron"
        VIOLET = "violet", "Violet"
        CYAN = "cyan", "Cyan"
        CORAL = "coral", "Corail"
        AMBER = "amber", "Ambre"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="projects",
        verbose_name="Propriétaire",
    )
    title = models.CharField("Titre", max_length=120)
    slug = models.SlugField("Slug", max_length=140, unique=True, blank=True)
    tagline = models.CharField("Accroche", max_length=180)
    description = models.TextField("Description")
    status = models.CharField(
        "Statut", max_length=10, choices=Status.choices, default=Status.IDEA
    )
    stack = models.CharField("Stack", max_length=200, blank=True)
    link = models.URLField("Lien externe", blank=True)
    accent = models.CharField(
        "Couleur", max_length=10, choices=Accent.choices, default=Accent.LIME
    )
    created_at = models.DateTimeField("Créé le", auto_now_add=True)
    updated_at = models.DateTimeField("Modifié le", auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Projet"
        verbose_name_plural = "Projets"

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("projects:detail", kwargs={"slug": self.slug})

    @property
    def stack_list(self):
        """La stack saisie en texte devient une liste de tags affichables."""
        return [item.strip() for item in re.split(r"[·,|]", self.stack) if item.strip()]
