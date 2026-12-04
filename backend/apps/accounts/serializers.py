from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings

from apps.accounts.models import User, UserRole
from apps.accounts.services import (
    confirm_password_reset,
    login_by_email,
    register_user,
    request_password_reset,
)


class AccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "email", "role")
        read_only_fields = fields


class AdminUserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, min_length=8, trim_whitespace=False)

    class Meta:
        model = User
        fields = (
            "id", "email", "password", "first_name", "last_name", "role",
            "is_active", "date_joined",
        )
        read_only_fields = ("id", "role", "date_joined")

    def validate_email(self, value):
        value = value.strip().lower()
        queryset = User.objects.filter(email__iexact=value)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("Cette adresse e-mail est déjà utilisée.")
        return value

    def create(self, validated_data):
        password = validated_data.pop("password", None)
        user = User(role=UserRole.ADMIN, **validated_data)
        user.username = validated_data["email"]
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if password:
            instance.set_password(password)
        instance.save()
        return instance


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=4096)
    role = serializers.ChoiceField(choices=(UserRole.OWNER, UserRole.DRIVER))

    def validate(self, attrs):
        unknown = self.initial_data.keys() - self.fields.keys()
        if unknown:
            raise serializers.ValidationError({k: ["Champ non autorisé."] for k in unknown})
        return attrs

    def create(self, validated_data):
        return register_user(**validated_data)


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=4096)

    def validate(self, attrs):
        return login_by_email(**attrs)


class RefreshSerializer(TokenRefreshSerializer):
    access = None  # Only the refresh token belongs to the request schema.
    refresh = serializers.CharField(max_length=8192, write_only=True)

    @transaction.atomic
    def validate(self, attrs):
        token = self.token_class(attrs["refresh"])
        # Recheck the blacklist in SimpleJWT after competing rotations have committed.
        user_id = token.get(api_settings.USER_ID_CLAIM)
        if not User.objects.select_for_update().filter(pk=user_id, is_active=True).exists():
            raise AuthenticationFailed()
        return super().validate(attrs)


class TokenPairSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)

    def create(self, validated_data):
        request_password_reset(**validated_data)
        return {"detail": "Si ce compte existe, un lien de réinitialisation a été envoyé."}


class PasswordResetDetailSerializer(serializers.Serializer):
    detail = serializers.CharField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField(max_length=200)
    token = serializers.CharField(max_length=200)
    new_password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        max_length=4096,
    )

    def create(self, validated_data):
        confirm_password_reset(**validated_data)
        return {"detail": "Mot de passe réinitialisé."}
