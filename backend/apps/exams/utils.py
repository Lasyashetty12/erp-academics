"""Shared helpers for exam, test, board-marks, report, and Paper Studio endpoints."""
from __future__ import annotations

import uuid
from typing import Any

from django.db import models

EXAM_ROLES = ("ADMIN", "PRINCIPAL", "EXAM_DEPARTMENT")


def prefixed_id(prefix: str) -> str:
    """Return a legacy-compatible prefixed UUID primary key (e.g. ``test-<uuid>``)."""
    return f"{prefix}-{uuid.uuid4()}"


def as_row(obj: models.Model, **extra: Any) -> dict[str, Any]:
    """Serialize a model instance keyed by DB column names, mirroring Express ``SELECT t.*``."""
    data = {f.column: getattr(obj, f.attname) for f in obj._meta.concrete_fields}
    data.update(extra)
    return data


def user_student_id(user) -> str | None:
    """Return the StudentProfile id linked to a STUDENT user, if any."""
    if getattr(user, "role", None) != "STUDENT":
        return None
    sp = getattr(user, "student_profile", None)
    return sp.id if sp else None


def user_teacher_id(user) -> str | None:
    """Return the TeacherProfile id linked to a user, if any."""
    tp = getattr(user, "teacher_profile", None)
    return tp.id if tp else None


def request_branch_id(request) -> str | None:
    """Resolve branch from ``?branch_id=`` / body ``branch_id`` with fallback to user branch."""
    return (
        request.query_params.get("branch_id")
        or (request.data.get("branch_id") if hasattr(request.data, "get") else None)
        or getattr(request.user, "branch_id", None)
    )


def to_number(value: Any, default: float | None = None) -> float | None:
    """Coerce JS-style numeric inputs; returns ``default`` for blanks or non-numeric values."""
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


BATCH_PALETTE = (
    "#2563eb", "#dc2626", "#16a34a", "#d97706", "#7c3aed", "#0891b2",
    "#db2777", "#65a30d", "#ea580c", "#4f46e5", "#059669", "#c026d3",
    "#0d9488", "#b45309", "#4338ca", "#be123c", "#0369a1", "#15803d",
)


def batch_color(class_id: str | None, section_id: str | None) -> str:
    """Deterministic seat color; must stay in sync with client/src/utils/batchColor.ts."""
    key = f"{class_id or ''}_{section_id or ''}"
    if not key:
        return "#64748b"
    h = 0
    for ch in key:
        # JS uses UTF-16 code units; ids are ASCII so ord() matches charCodeAt().
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return BATCH_PALETTE[h % len(BATCH_PALETTE)]


def competition_rank(values: list[float]) -> list[int]:
    """SQL ``RANK() OVER (ORDER BY v DESC)`` semantics for a list of values (ties share rank)."""
    order = sorted(range(len(values)), key=lambda i: values[i], reverse=True)
    ranks = [0] * len(values)
    prev_val = None
    prev_rank = 0
    for pos, idx in enumerate(order, start=1):
        if values[idx] != prev_val:
            prev_rank = pos
            prev_val = values[idx]
        ranks[idx] = prev_rank
    return ranks
