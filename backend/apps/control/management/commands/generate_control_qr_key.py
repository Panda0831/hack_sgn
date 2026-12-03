import base64
import json

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Génère une graine Ed25519 pour CONTROL_QR_KEYS."

    def add_arguments(self, parser):
        parser.add_argument("--kid", default="dev")

    def handle(self, *args, **options):
        kid = options["kid"]
        private_key = Ed25519PrivateKey.generate()
        seed = private_key.private_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PrivateFormat.Raw,
            encryption_algorithm=serialization.NoEncryption(),
        )
        public = private_key.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        seed_b64 = base64.urlsafe_b64encode(seed).decode().rstrip("=")
        public_b64 = base64.urlsafe_b64encode(public).decode().rstrip("=")
        keys = json.dumps({kid: seed_b64}, separators=(",", ":"))
        self.stdout.write(f"CONTROL_QR_ACTIVE_KID={kid}")
        self.stdout.write(f"CONTROL_QR_KEYS={keys}")
        self.stdout.write(f"# clé publique {kid}: {public_b64}")
