from urllib.parse import urlsplit

import segno
from django.conf import settings
from django.template.loader import render_to_string
from django.utils import timezone
from weasyprint import HTML
from weasyprint.urls import URLFetcher, URLFetchingError

from apps.registry.models import CertificateTemplate, IssuedDocumentType

MAX_PDF_SIZE = 5 * 1024 * 1024


class DocumentGenerationError(Exception):
    pass


class _SafeURLFetcher(URLFetcher):
    def __init__(self):
        super().__init__(allow_redirects=False)

    def fetch(self, url, headers=None):
        if not url.startswith("data:image/svg+xml") or len(url) > 100_000:
            raise URLFetchingError("Only generated QR data images are permitted.")
        return super().fetch(url, headers)


def _verification_url(document):
    base_url = settings.ISSUED_DOCUMENT_VERIFY_BASE_URL.rstrip("/")
    parsed_base_url = urlsplit(base_url)
    if (
        parsed_base_url.scheme not in {"http", "https"}
        or not parsed_base_url.netloc
        or parsed_base_url.username
        or parsed_base_url.password
        or parsed_base_url.query
        or parsed_base_url.fragment
    ):
        raise DocumentGenerationError(
            "An absolute HTTP(S) verification base URL is required."
        )
    path = (
        "/api/v1/issued-documents/verify/"
        f"{document.verification_token}/"
    )
    return f"{base_url}{path}"


def render_issued_document_pdf(document, *, issued_at):
    if not document.is_demo and not CertificateTemplate.objects.filter(
        document_type=document.document_type,
        version=document.template_version,
        is_approved=True,
    ).exists():
        raise DocumentGenerationError("The issued template is no longer approved.")
    if document.document_type == IssuedDocumentType.CAPACITY_CERTIFICATE:
        template_name = "registry/issued_documents/capacity_certificate.html"
    elif document.document_type == IssuedDocumentType.OPERATING_AUTHORIZATION:
        template_name = "registry/issued_documents/operating_authorization.html"
    else:
        raise DocumentGenerationError("Unsupported issued-document type.")

    verification_url = _verification_url(document)
    qr_image = segno.make_qr(verification_url, error="Q").svg_data_uri(scale=5)
    html = render_to_string(
        template_name,
        {
            "document": document,
            "snapshot": document.snapshot,
            "issued_at": timezone.localtime(issued_at),
            "expires_at": (
                timezone.localtime(document.expires_at)
                if document.expires_at is not None
                else None
            ),
            "is_demo": document.is_demo,
            "qr_image": qr_image,
            "verification_url": verification_url,
        },
    )
    try:
        pdf = HTML(string=html, url_fetcher=_SafeURLFetcher()).write_pdf()
    except (OSError, ValueError, TypeError) as exc:
        raise DocumentGenerationError("Could not render the issued document.") from exc
    if not pdf.startswith(b"%PDF-") or len(pdf) > MAX_PDF_SIZE:
        raise DocumentGenerationError("Generated PDF failed integrity checks.")
    return pdf
