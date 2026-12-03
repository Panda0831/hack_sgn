from datetime import timedelta
from pathlib import Path

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.registry.models import Document, Vehicle
from apps.registry.storage import private_storage


class Command(BaseCommand):
    help = "Liste les fichiers privés orphelins âgés de plus de 24 h. --delete les supprime."

    def add_arguments(self, parser):
        parser.add_argument("--delete", action="store_true")

    def handle(self, *args, **options):
        referenced = set(Document.objects.values_list("file", flat=True))
        referenced.update(Vehicle.objects.values_list("photo", flat=True))
        root = Path(private_storage.location)
        cutoff = (timezone.now() - timedelta(hours=24)).timestamp()
        count = 0
        for path in (root / "registry").rglob("*"):
            if path.is_symlink() or not path.is_file():
                continue
            name = path.relative_to(root).as_posix()
            if name in referenced or path.stat().st_mtime >= cutoff:
                continue
            if options["delete"]:
                private_storage.delete(name)
            count += 1
        self.stdout.write(f"{count} fichier(s) {'supprimé(s)' if options['delete'] else 'orphelin(s) à supprimer'}.")
