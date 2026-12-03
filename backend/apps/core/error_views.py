from django.http import JsonResponse
from django.views import defaults

from apps.core.errors import ERRORS


def not_found(request, exception):
    if request.path_info.startswith("/api/"):
        code, message = ERRORS[404]
        return JsonResponse({"code": code, "message": message, "details": {}}, status=404)
    return defaults.page_not_found(request, exception)


def server_error(request):
    if request.path_info.startswith("/api/"):
        return JsonResponse(
            {"code": "INTERNAL_ERROR", "message": "Erreur interne", "details": {}},
            status=500,
        )
    return defaults.server_error(request)
