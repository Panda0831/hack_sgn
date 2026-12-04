import base64
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.conf import settings

from apps.core.errors import DependencyUnavailable


class TokenError(Exception):
    """Erreur de décodage ou de vérification d'un jeton QR."""

    def __init__(self, reason_code):
        self.reason_code = reason_code
        super().__init__(reason_code)


@dataclass(frozen=True)
class KeyMaterial:
    kid: str
    private_key: Ed25519PrivateKey
    public_key: str


def _b64e(value):
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


def _b64d(value):
    try:
        raw = value.encode()
        return base64.urlsafe_b64decode(raw + b"=" * (-len(raw) % 4))
    except (ValueError, TypeError) as exc:
        raise TokenError("INVALID_TOKEN") from exc


def _keyring():
    raw = getattr(settings, "CONTROL_QR_KEYS", "")
    if not raw:
        raise DependencyUnavailable("Clé de signature QR non configurée")
    try:
        entries = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise DependencyUnavailable("Configuration de clé QR invalide") from exc
    if not isinstance(entries, dict) or not entries:
        raise DependencyUnavailable("Configuration de clé QR invalide")

    keys = {}
    for kid, value in entries.items():
        if isinstance(value, str):
            seed_b64 = value
        elif isinstance(value, dict):
            seed_b64 = value.get("private") or value.get("private_key")
        else:
            seed_b64 = None
        if not seed_b64:
            raise DependencyUnavailable(f"Clé QR absente pour kid={kid}")
        try:
            seed = _b64d(seed_b64)
            if len(seed) != 32:
                raise ValueError("La graine Ed25519 doit faire 32 octets")
            private_key = Ed25519PrivateKey.from_private_bytes(seed)
        except (ValueError, TokenError) as exc:
            raise DependencyUnavailable(f"Clé QR invalide pour kid={kid}") from exc
        public = private_key.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        keys[str(kid)] = KeyMaterial(
            kid=str(kid),
            private_key=private_key,
            public_key=_b64e(public),
        )
    return keys


def active_key():
    keys = _keyring()
    kid = str(getattr(settings, "CONTROL_QR_ACTIVE_KID", ""))
    if kid not in keys:
        raise DependencyUnavailable("Clé QR active introuvable")
    return keys[kid]


def public_keys():
    return [
        {"kid": material.kid, "key": material.public_key}
        for _, material in sorted(_keyring().items())
    ]


def sign_token(*, qr_id, subject_id, subject_type, issued_at):
    key = active_key()
    payload = {
        "v": 1,
        "jti": str(qr_id),
        "sub": str(subject_id),
        "typ": str(subject_type),
        "iat": issued_at.astimezone(UTC).isoformat(),
        "kid": key.kid,
    }
    return _sign_payload(payload, key)


def sign_issued_document_token(
    *, document_id, verification_id, document_type, approved_at
):
    key = active_key()
    payload = {
        "v": 1,
        "jti": str(document_id),
        "sub": str(verification_id),
        "typ": "ISSUED_DOCUMENT",
        "doc_type": str(document_type),
        "iat": approved_at.astimezone(UTC).isoformat(),
        "kid": key.kid,
    }
    return _sign_payload(payload, key)


def _sign_payload(payload, key):
    payload_b64 = _b64e(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    )
    signing_input = f"v1.{payload_b64}".encode()
    signature = key.private_key.sign(signing_input)
    return f"v1.{payload_b64}.{_b64e(signature)}"


def verify_token(token):
    payload = _verify_signed_payload(token)
    if payload.get("typ") not in {"VEHICLE", "DRIVER"}:
        raise TokenError("INVALID_TOKEN")
    _validate_common_payload(payload)
    return payload


def verify_issued_document_token(token):
    payload = _verify_signed_payload(token)
    if (
        payload.get("typ") != "ISSUED_DOCUMENT"
        or payload.get("doc_type")
        not in {"CAPACITY_CERTIFICATE", "OPERATING_AUTHORIZATION"}
    ):
        raise TokenError("INVALID_TOKEN")
    _validate_common_payload(payload)
    return payload


def _verify_signed_payload(token):
    if not isinstance(token, str) or len(token) > 4096:
        raise TokenError("INVALID_TOKEN")
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != "v1":
        raise TokenError("INVALID_TOKEN")
    _, payload_b64, signature_b64 = parts
    try:
        payload = json.loads(_b64d(payload_b64))
    except (json.JSONDecodeError, UnicodeDecodeError, TypeError) as exc:
        raise TokenError("INVALID_TOKEN") from exc
    if not isinstance(payload, dict):
        raise TokenError("INVALID_TOKEN")
    if payload.get("v") != 1:
        raise TokenError("INVALID_TOKEN")

    kid = str(payload.get("kid", ""))
    key = _keyring().get(kid)
    if key is None:
        raise TokenError("UNKNOWN_KEY")

    try:
        key.private_key.public_key().verify(
            _b64d(signature_b64),
            f"v1.{payload_b64}".encode(),
        )
    except InvalidSignature as exc:
        raise TokenError("INVALID_SIGNATURE") from exc
    except (ValueError, TypeError) as exc:
        raise TokenError("INVALID_TOKEN") from exc

    return payload


def _validate_common_payload(payload):
    for field in ("jti", "sub"):
        try:
            UUID(str(payload.get(field)))
        except (TypeError, ValueError) as exc:
            raise TokenError("INVALID_TOKEN") from exc
    try:
        datetime.fromisoformat(str(payload.get("iat")))
    except (TypeError, ValueError) as exc:
        raise TokenError("INVALID_TOKEN") from exc
