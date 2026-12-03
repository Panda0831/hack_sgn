from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings

from apps.accounts.models import User, UserRole
from apps.accounts.services import login_by_email, register_user


class AccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "email", "role")
        read_only_fields = fields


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
