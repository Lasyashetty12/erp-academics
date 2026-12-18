"""Read-only access to the 8 external question-bank Postgres databases (Math/Phy/Chem/Bio x Class 11/12)."""
from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import connections

POOL_NAMES = {
    "MATH_11": "Mathematics Class 11",
    "MATH_12": "Mathematics Class 12",
    "CHEM_11": "Chemistry Class 11",
    "CHEM_12": "Chemistry Class 12",
    "BIO_11": "Biology Class 11",
    "BIO_12": "Biology Class 12",
    "PHY_11": "Physics Class 11",
    "PHY_12": "Physics Class 12",
}


class QuestionPoolNotConfigured(Exception):
    """Raised when a DB_<KEY>_URL environment variable is not set."""


class QuestionPoolRouter:
    """Keep Django models and migrations off the external question-bank databases."""

    def db_for_read(self, model, **hints):
        return None

    def db_for_write(self, model, **hints):
        return None

    def allow_relation(self, obj1, obj2, **hints):
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if db.startswith("qp_"):
            return False
        return None


def pool_key(subject: str, klass: str | int) -> str:
    """Map subject + class to a pool key, mirroring getPoolKey() in questionPools.ts."""
    s = str(subject or "").upper()
    k = str(klass or "")
    c = "12" if ("12" in k or "II" in k or "2" in k) else "11"
    if "MATH" in s:
        return f"MATH_{c}"
    if "CHEM" in s:
        return f"CHEM_{c}"
    if "BIO" in s:
        return f"BIO_{c}"
    return f"PHY_{c}"


def alias_for(key: str) -> str:
    alias = f"qp_{key.lower()}"
    if alias not in settings.DATABASES:
        raise QuestionPoolNotConfigured(f"Database connection string for {key} is not configured.")
    return alias


def run(key: str, sql: str, params: list[Any] | tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    """Execute a read-only query (``%s`` placeholders) and return rows as dicts."""
    with connections[alias_for(key)].cursor() as cur:
        cur.execute(sql, list(params))
        cols = [c[0] for c in cur.description or []]
        return [dict(zip(cols, row)) for row in cur.fetchall()]


def pool_health() -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    for key in POOL_NAMES:
        try:
            rows = run(key, "SELECT count(*) AS total FROM questions")
            results[key] = {"status": "CONNECTED", "count": int(rows[0]["total"] if rows else 0)}
        except Exception as exc:  # noqa: BLE001 - surface per-pool failure without failing all pools
            results[key] = {"status": "ERROR", "error": str(exc)}
    return results
