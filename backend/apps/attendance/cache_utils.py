"""Server-side cache for the attendance overview screens.

Overview responses are the same for every staff member who can view them, so they are kept for a
minute. A save bumps a version number, which makes every cached overview stale at once.
"""

from functools import wraps

from django.core.cache import cache
from rest_framework.response import Response

VERSION_KEY = "attendance:version"
TTL_SECONDS = 60


def _version() -> int:
    version = cache.get(VERSION_KEY)
    if version is None:
        cache.add(VERSION_KEY, 1, timeout=None)
        version = cache.get(VERSION_KEY) or 1
    return version


def bump_attendance_version() -> None:
    """Call after any attendance is saved, so the overviews are recalculated on the next read."""
    try:
        cache.incr(VERSION_KEY)
    except ValueError:
        cache.set(VERSION_KEY, _version() + 1, timeout=None)


def cached_overview(view_get):
    """Wrap an APIView.get that returns a 200 Response: serve it from cache while the version is unchanged."""

    @wraps(view_get)
    def wrapper(self, request, *args, **kwargs):
        key = f"attendance:{_version()}:{type(self).__name__}:{request.get_full_path()}"
        hit = cache.get(key)
        if hit is not None:
            return Response(hit)
        response = view_get(self, request, *args, **kwargs)
        if getattr(response, "status_code", None) == 200:
            cache.set(key, response.data, timeout=TTL_SECONDS)
        return response

    return wrapper
