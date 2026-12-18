"""Audit log recording helper matching Express logAudit semantics."""
from __future__ import annotations

import json
import logging
from typing import Any

from apps.core.models import AuditLog

logger = logging.getLogger(__name__)


def get_client_ip(request) -> str:
    """Resolve client IP from X-Forwarded-For (behind Cloudflare/Render) or REMOTE_ADDR."""
    if request is None:
        return ""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.META.get("REMOTE_ADDR") or "")[:64]


def log_audit(
    request,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    details: Any = None,
    user=None,
) -> None:
    """Record an audit trail row cleanly without failing the primary request."""
    try:
        actor = user or (getattr(request, "user", None) if request else None)
        is_auth = bool(actor and getattr(actor, "is_authenticated", False))
        AuditLog.objects.create(
            user=actor if is_auth else None,
            user_name=getattr(actor, "name", None) if is_auth else None,
            role=getattr(actor, "role", None) if is_auth else None,
            action=action[:128],
            entity_type=entity_type[:128],
            entity_id=str(entity_id)[:64] if entity_id else None,
            details_json=json.dumps(details if details is not None else {}),
            ip_address=get_client_ip(request),
        )
    except Exception:
        logger.exception("Failed to write audit log entry for %s", action)
