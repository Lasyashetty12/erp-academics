from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.common.views import branches, branding, health

urlpatterns = [
    path("api/questions/", include("apps.questions.urls")),
    path("api/online-tests/", include("apps.online_tests.urls")),
    path("api/health", health, name="health"),
    path("api/branches", branches, name="branches"),
    path("api/branding", branding, name="branding"),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/academics/", include("apps.academics.urls")),
    path("api/", include("apps.academics.urls_people")),
    path("api/", include("apps.campus.urls")),
    path("api/", include("apps.exams.urls_workspace")),
    path("api/timetable/", include("apps.timetable.urls")),
    path("api/attendance/", include("apps.attendance.urls")),
    path("api/exams/", include("apps.exams.urls")),
    path("api/qpaper/", include("qpaper.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]

if settings.DEBUG:
    # Uploaded photos are served by Django only in development; production uses the storage backend.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
