"""Consistent JSON error payload helper matching frontend expectations ({ error: ... })."""
from typing import Any

from rest_framework.response import Response
from rest_framework.views import exception_handler


def erp_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """Attach an `error` string field alongside DRF detail errors for existing UI clients."""
    response = exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(response.data, dict) and "error" not in response.data:
        detail = response.data.get("detail")
        if detail:
            response.data["error"] = str(detail)
        else:
            first_msg = next(iter(response.data.values()), "Request failed")
            if isinstance(first_msg, (list, tuple)) and first_msg:
                first_msg = first_msg[0]
            response.data["error"] = str(first_msg)
    return response
