from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework.exceptions import (
    AuthenticationFailed,
    PermissionDenied,
    ValidationError,
)
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User


def register_user(*, email, password, role):
    raise PermissionDenied("L'inscription publique est désactivée.")


def login_by_email(*, email, password):
    try:
        user = User.objects.get(email__iexact=email.strip())
    except User.DoesNotExist:
        # Match the password-hashing cost of an existing account.
        User().set_password(password)
        raise AuthenticationFailed() from None
    if not user.check_password(password) or not user.is_active:
        raise AuthenticationFailed()
    refresh = RefreshToken.for_user(user)
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


def request_password_reset(*, email):
    user = User.objects.filter(email__iexact=email.strip(), is_active=True).first()
    if user is not None:
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        send_mail(
            "Réinitialisation du mot de passe Mobi501",
            f"uid={uid}&token={token}",
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
            fail_silently=False,
        )


def confirm_password_reset(*, uid, token, new_password):
    try:
        user_id = force_str(urlsafe_base64_decode(uid))
        user = User.objects.get(pk=user_id, is_active=True)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        raise ValidationError({"token": ["Lien de réinitialisation invalide ou expiré."]}) from None
    if not default_token_generator.check_token(user, token):
        raise ValidationError({"token": ["Lien de réinitialisation invalide ou expiré."]})
    try:
        validate_password(new_password, user)
    except Exception as error:
        raise ValidationError({"new_password": list(error.messages)}) from error
    user.set_password(new_password)
    user.save(update_fields=("password",))
