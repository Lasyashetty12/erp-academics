"""Small middleware shared by the ERP."""


class NoStoreApiMiddleware:
    """Tells browsers, the service worker and any proxy never to keep an API answer, so every screen shows what is in the database now."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith("/api/") and "Cache-Control" not in response:
            response["Cache-Control"] = "no-store"
        return response


class HealthCheckMiddleware:
    """Answers GET /api/health before anything checks the Host header or forces https.

    Render's health check calls the service by its private address (for example 10.x.x.x:10000), which is
    not in DJANGO_ALLOWED_HOSTS, so Django would reject it with 400 and the deploy would never go live.
    Only this one path is answered here; every other request goes through the normal host checks.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == "GET" and request.path == "/api/health":
            from .views import health

            return health(request)
        return self.get_response(request)
