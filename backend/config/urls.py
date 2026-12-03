from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from apps.core.api import TeamSwaggerView

urlpatterns = [
    path("api/docs/", TeamSwaggerView.as_view(), name="swagger"),
    path("api/v1/", include("apps.core.api_urls")),
    path("api/v1/", include("apps.accounts.api_urls")),
    path("admin/", admin.site.urls),
    path("", include("apps.core.urls")),
    path("compte/", include("apps.accounts.urls")),
    path("projets/", include("apps.projects.urls")),
]

for module in ("registry", "control", "mobility", "analytics", "notifications", "ai_agents"):
    urlpatterns.append(path("api/v1/", include(f"apps.{module}.urls")))

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

handler404 = "apps.core.error_views.not_found"
handler500 = "apps.core.error_views.server_error"
