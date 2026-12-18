"""Middleware normalizing /api/* trailing slashes without POST redirect loss."""
from __future__ import annotations


class StripApiTrailingSlashMiddleware:
    """Allow clients to call /api/foo or /api/foo/ identically without duplicating OpenAPI paths."""

    EXCLUDED_PREFIXES = ("/api/schema/", "/api/docs/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        if (
            path.startswith("/api/")
            and len(path) > 5
            and path.endswith("/")
            and path not in self.EXCLUDED_PREFIXES
        ):
            request.path_info = path.rstrip("/")
        return self.get_response(request)
