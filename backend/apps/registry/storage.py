import uuid
from contextlib import contextmanager
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from django.utils import timezone

MAX_UPLOAD_SIZE = 5 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}

_MAGIC_SIGNATURES = (
    (b"%PDF-", ".pdf"),
    (b"\xff\xd8\xff", ".jpg"),
    (b"\x89PNG\r\n\x1a\n", ".png"),
)


def private_media_root():
    return getattr(settings, "PRIVATE_MEDIA_ROOT", settings.BASE_DIR / "private_media")


class PrivateFileStorage(FileSystemStorage):
    """Stockage privé, non servi par l’URL publique de MEDIA_ROOT."""

    def __init__(self, **kwargs):
        super().__init__(
            location=private_media_root(),
            base_url=None,
            file_permissions_mode=0o600,
            directory_permissions_mode=0o700,
            **kwargs,
        )

    def url(self, name):
        raise ValueError("Les fichiers du registre ne sont pas exposés publiquement.")


private_storage = PrivateFileStorage()


def _safe_suffix(filename):
    suffix = Path(filename or "").suffix.lower()
    return suffix if suffix in ALLOWED_EXTENSIONS else ""


def document_upload_to(instance, filename):
    return (
        f"registry/documents/{timezone.now():%Y/%m}/{uuid.uuid4().hex}"
        f"{_safe_suffix(filename)}"
    )


def issued_document_upload_to(instance, filename):
    return (
        f"issued_documents/{timezone.now():%Y/%m}/{instance.pk}/"
        f"{uuid.uuid4().hex}.pdf"
    )


def photo_upload_to(instance, filename):
    return (
        f"registry/photos/{timezone.now():%Y/%m}/{uuid.uuid4().hex}"
        f"{_safe_suffix(filename)}"
    )


def validate_upload(upload, *, images_only=False):
    """Valide taille et signature binaire, puis renvoie l’extension sûre."""
    if upload is None:
        raise ValidationError("Un fichier est obligatoire.")
    if upload.size > MAX_UPLOAD_SIZE:
        raise ValidationError("Le fichier dépasse la taille maximale de 5 Mo.")
    upload.seek(0)
    head = upload.read(8)
    upload.seek(0)
    for signature, extension in _MAGIC_SIGNATURES:
        if head.startswith(signature):
            if images_only and extension == ".pdf":
                raise ValidationError("Seules les images JPEG ou PNG sont acceptées.")
            return extension
    raise ValidationError("Format non pris en charge : PDF, JPEG ou PNG attendu.")


@contextmanager
def cleanup_failed_upload(field, previous_name=""):
    """Remove a newly written file when its database write fails."""
    try:
        yield
    except Exception:
        if field._committed and field.name and field.name != previous_name:
            field.storage.delete(field.name)
        raise
