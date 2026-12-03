"""Données de démonstration : `python manage.py seed`."""

import os

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from apps.accounts.models import User
from apps.projects.models import Project

DEMO_PROJECTS = [
    {
        "title": "Atlas",
        "tagline": "La carte vivante des idées qui circulent dans l'équipe.",
        "description": (
            "Atlas transforme les notes éparpillées en une carte explorable. "
            "Chaque idée garde son contexte, ses liens et son état d'avancement."
        ),
        "status": Project.Status.SHIPPED,
        "stack": "Django · HTMX · Canvas",
        "accent": Project.Accent.LIME,
    },
    {
        "title": "Nova Studio",
        "tagline": "Un générateur d'identité visuelle pour les projets à impact.",
        "description": (
            "Une interface guidée qui produit palette, typographie et modèles "
            "de présentation en moins de deux minutes."
        ),
        "status": Project.Status.BUILDING,
        "stack": "Django · Alpine.js · CSS",
        "accent": Project.Accent.VIOLET,
    },
    {
        "title": "Pulse",
        "tagline": "Le tableau de bord qui rend les données compréhensibles.",
        "description": (
            "Pulse agrège les signaux faibles et les transforme en lecture claire, "
            "avec des animations qui racontent l'évolution dans le temps."
        ),
        "status": Project.Status.SHIPPED,
        "stack": "Python · Chart.js · WCAG",
        "accent": Project.Accent.CYAN,
    },
    {
        "title": "Field Notes",
        "tagline": "Carnet de terrain pour les équipes qui prototypent vite.",
        "description": (
            "Un espace léger pour documenter les essais, les décisions et les "
            "apprentissages sans casser le rythme du hackathon."
        ),
        "status": Project.Status.IDEA,
        "stack": "Django · SQLite · Markdown",
        "accent": Project.Accent.CORAL,
    },
    {
        "title": "Signal",
        "tagline": "Alertes intelligentes pour les produits connectés.",
        "description": (
            "Signal détecte les changements inhabituels et envoie un résumé lisible "
            "à la bonne personne, au bon moment."
        ),
        "status": Project.Status.BUILDING,
        "stack": "Django · WebSockets · Redis",
        "accent": Project.Accent.AMBER,
    },
    {
        "title": "Nomad",
        "tagline": "Le passeport numérique des communautés itinérantes.",
        "description": (
            "Une identité portable qui suit les membres d'un collectif à travers "
            "les villes, les événements et les projets."
        ),
        "status": Project.Status.IDEA,
        "stack": "Django · QR · PWA",
        "accent": Project.Accent.VIOLET,
    },
]


class Command(BaseCommand):
    help = "Crée les comptes et projets de démonstration (idempotent)."

    @transaction.atomic
    def handle(self, *args, **options):
        demo, demo_created = User.objects.get_or_create(
            username="demo",
            defaults={"email": "demo@example.com"},
        )
        if demo_created:
            demo.set_password(os.environ.get("DEMO_PASSWORD") or None)
            demo.save()
            self.stdout.write(self.style.SUCCESS("Compte démo créé."))
        else:
            self.stdout.write("Compte démo déjà présent.")

        admin, admin_created = User.objects.get_or_create(
            username="admin",
            defaults={"email": "admin@example.com", "is_staff": True, "is_superuser": True},
        )
        if admin_created:
            admin.set_password(os.environ.get("DEMO_ADMIN_PASSWORD") or None)
            admin.save()
            self.stdout.write(self.style.SUCCESS("Compte admin créé."))
        else:
            self.stdout.write("Compte admin déjà présent.")

        for data in DEMO_PROJECTS:
            slug = slugify(data["title"])
            _, created = Project.objects.update_or_create(
                slug=slug,
                defaults={**data, "owner": demo},
            )
            self.stdout.write(
                f"{'Projet créé ' if created else 'Projet à jour'} : {data['title']}"
            )

        self.stdout.write(
            self.style.SUCCESS(
                "\nTemplate prêt ! Lance `python manage.py runserver` puis "
                "http://127.0.0.1:8000/"
            )
        )
