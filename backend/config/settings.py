"""Réglages Django — optimisés pour un usage local de hackathon."""

import json
import os
from pathlib import Path

from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent.parent

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
ALLOWED_HOSTS = os.environ.get(
    "DJANGO_ALLOWED_HOSTS",
    "localhost 127.0.0.1 [::1]",
).split()

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.gis",
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "drf_spectacular_sidecar",
    "apps.registry",
    "apps.control",
    "apps.mobility",
    "apps.analytics",
    "apps.notifications",
    "apps.ai_agents",
    "apps.core",
    "apps.accounts",
    "apps.projects",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "apps.core.middleware.api_timezone",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.contrib.gis.db.backends.postgis",
        "NAME": os.environ.get("POSTGRES_DB", "mobi501"),
        "USER": os.environ.get("POSTGRES_USER", "mobi501"),
        "PASSWORD": os.environ["POSTGRES_PASSWORD"],
        "HOST": os.environ.get("POSTGRES_HOST", "db"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "OPTIONS": {"connect_timeout": 3},
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

LANGUAGE_CODE = "fr"
TIME_ZONE = "Indian/Antananarivo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "accounts:profile"
LOGOUT_REDIRECT_URL = "core:landing"


LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "redact_issued_document_token": {
            "()": "apps.core.logging_filters.RedactIssuedDocumentTokenFilter",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["redact_issued_document_token"],
        },
    },
    "loggers": {
        "apps.core": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        "django.server": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        "django.request": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
    },
}

AUTH_USER_MODEL = "accounts.User"
CORS_URLS_REGEX = r"^/api/.*$"
CORS_ALLOWED_ORIGINS = os.environ.get("CORS_ALLOWED_ORIGINS", "").split()
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "EXCEPTION_HANDLER": "apps.core.errors.api_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",
    "PAGE_SIZE": 20,
}
SIMPLE_JWT = {"ROTATE_REFRESH_TOKENS": True, "BLACKLIST_AFTER_ROTATION": True}
SPECTACULAR_SETTINGS = {
    "TITLE": "Mobi501",
    "VERSION": "1.0",
    "OAS_VERSION": "3.0.3",
    "SERVE_PERMISSIONS": ["rest_framework.permissions.IsAdminUser"],
    "SERVE_INCLUDE_SCHEMA": True,
    "ENUM_NAME_OVERRIDES": {
        "HealthStatus": ["ok"],
        "RegistryStatus": "apps.registry.models.Status",
        "DocumentTypeEnum": "apps.registry.models.DocumentType",
        "IssuedDocumentTypeEnum": "apps.registry.models.IssuedDocumentType",
        "AccountRoleEnum": "apps.accounts.models.UserRole",
        "PublicRegistrationRoleEnum": ["OWNER", "DRIVER"],
    },
    "SWAGGER_UI_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
}
CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://redis:6379/0")
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    "notifications-expiry-reminders-daily": {
        "task": "apps.notifications.tasks.send_daily_expiry_reminders",
        "schedule": crontab(hour=7, minute=0),
    },
    "issued-documents-generation-reconciliation": {
        "task": "apps.registry.tasks.reconcile_issued_document_generations",
        "schedule": crontab(minute="*/1"),
    },
}

CONTROL_QR_KEYS = os.environ.get("CONTROL_QR_KEYS", "")
CONTROL_QR_ACTIVE_KID = os.environ.get("CONTROL_QR_ACTIVE_KID", "dev")
CONTROL_SYNC_MAX_AGE_SECONDS = int(
    os.environ.get("CONTROL_SYNC_MAX_AGE_SECONDS", "86400")
)
CONTROL_SYNC_MAX_ITEMS = int(os.environ.get("CONTROL_SYNC_MAX_ITEMS", "100"))
CONTROL_INSPECTION_FUTURE_SKEW_SECONDS = int(
    os.environ.get("CONTROL_INSPECTION_FUTURE_SKEW_SECONDS", "300")
)
GEMINI_KEY = os.environ.get("GEMINI_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
ISSUED_DOCUMENT_DEMO_MODE = os.environ.get(
    "ISSUED_DOCUMENT_DEMO_MODE", "0"
) == "1"
ISSUED_DOCUMENT_RULES = json.loads(
    os.environ.get("ISSUED_DOCUMENT_RULES_JSON", "{}")
)
if not isinstance(ISSUED_DOCUMENT_RULES, dict):
    raise ValueError("ISSUED_DOCUMENT_RULES_JSON must be a JSON object.")
ISSUED_DOCUMENT_VERIFY_BASE_URL = os.environ.get(
    "ISSUED_DOCUMENT_VERIFY_BASE_URL", ""
).rstrip("/")
ISSUED_DOCUMENT_MAX_GENERATION_ATTEMPTS = 4
