from rest_framework import exceptions
from rest_framework.views import exception_handler


class DependencyUnavailable(exceptions.APIException):
    status_code = 503
    default_detail = "Dépendance indisponible"


class Conflict(exceptions.APIException):
    status_code = 409
    default_detail = "Conflit métier"


ERRORS = {
    400: ("VALIDATION_ERROR", "Données invalides"),
    401: ("AUTHENTICATION_ERROR", "Authentification requise"),
    403: ("PERMISSION_DENIED", "Accès refusé"),
    404: ("NOT_FOUND", "Ressource introuvable"),
    405: ("METHOD_NOT_ALLOWED", "Méthode non autorisée"),
    406: ("NOT_ACCEPTABLE", "Format de réponse indisponible"),
    409: ("CONFLICT", "Conflit métier"),
    415: ("UNSUPPORTED_MEDIA_TYPE", "Format de requête non pris en charge"),
    429: ("THROTTLED", "Trop de requêtes"),
    503: ("DEPENDENCY_UNAVAILABLE", "Dépendance indisponible"),
}


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None  # Django handles unexpected exceptions and rolls back the request.
    code, message = ERRORS.get(response.status_code, ("API_ERROR", "Erreur API"))
    details = {}
    if isinstance(exc, exceptions.ValidationError) and isinstance(exc.detail, dict):
        details = {k: v for k, v in exc.detail.items() if k != "non_field_errors"}
    response.data = {"code": code, "message": message, "details": details}
    return response
