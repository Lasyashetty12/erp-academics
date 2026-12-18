"""Root URL routing for Demo ERP Django 5 + DRF API (same /api/* paths as the Express server)."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.common.health import HealthCheckView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health", HealthCheckView.as_view(), name="api-health-noslash"),
    path("api/health/", HealthCheckView.as_view(), name="api-health"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/", include("apps.core.urls")),
    path("api/", include("apps.academics.urls")),
    path("api/", include("apps.attendance.urls")),
    path("api/", include("apps.campus.urls")),
    path("api/", include("apps.exams.urls")),
]

if settings.DEBUG and not getattr(settings, "R2_ENABLED", False):
    # Local dev only: serve uploaded media (production uses Cloudflare R2).
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
