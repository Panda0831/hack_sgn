from uuid import uuid4

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User, UserRole


def register_user(*, email, password, role):
    if role not in (UserRole.OWNER, UserRole.DRIVER):
        raise ValidationError({"role": ["Ce rôle est réservé à l’administration."]})
    email = email.strip().lower()
    user = User(email=email, username=uuid4().hex, role=role)
    try:
        validate_password(password, user=user)
    except ValidationError as exc:
        raise ValidationError({"password": exc.messages}) from exc
    user.set_password(password)
    try:
        with transaction.atomic():
            user.save(force_insert=True)
    except IntegrityError as exc:
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError({"email": ["Cette adresse est déjà utilisée."]}) from exc
        raise
    return user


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
