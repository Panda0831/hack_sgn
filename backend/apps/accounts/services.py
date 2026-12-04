from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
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
