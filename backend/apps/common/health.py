"""Healthcheck endpoint matching /api/health contract and verifying DB/cache connectivity."""
from django.core.cache import cache
from django.db import connections
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthResponseSerializer(serializers.Serializer):
    """OpenAPI schema serializer for /api/health."""

    status = serializers.CharField()
    institution = serializers.CharField()
    database = serializers.CharField()
    cache = serializers.CharField()
    timestamp = serializers.DateTimeField()


class HealthCheckView(APIView):
    """Unauthenticated liveness/readiness endpoint for Render and UptimeRobot."""

    permission_classes = (AllowAny,)
    authentication_classes = ()
    throttle_classes = ()

    @extend_schema(responses=HealthResponseSerializer, tags=["system"])
    def get(self, request):
        db_ok = True
        try:
            with connections["default"].cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except Exception:
            db_ok = False

        cache_ok = True
        try:
            cache.set("erp:health:ping", "ok", timeout=5)
            cache_ok = cache.get("erp:health:ping") == "ok"
        except Exception:
            cache_ok = False

        code = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE
        return Response(
            {
                "status": "ok" if db_ok else "degraded",
                "institution": "Demo ERP",
                "database": "ok" if db_ok else "error",
                "cache": "ok" if cache_ok else "error",
                "timestamp": timezone.now().isoformat(),
            },
            status=code,
        )
