from datetime import UTC

from django.utils import timezone


def api_timezone(get_response):
    def middleware(request):
        if request.path_info.startswith("/api/"):
            with timezone.override(UTC):
                return get_response(request)
        return get_response(request)

    return middleware
