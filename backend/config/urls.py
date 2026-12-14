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
    path("api/timetable/", include("apps.timetable.urls")),
    path("api/attendance/", include("apps.attendance.urls")),
    path("api/exams/", include("apps.exams.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]
