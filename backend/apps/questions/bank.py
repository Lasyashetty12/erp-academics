"""READ-ONLY access to the college question banks. The banks belong to the live college system: this module
only ever runs SELECT, and every connection is opened read-only.

Environment (in backend/.env, never committed):
    DB_PHY_11_URL, DB_PHY_12_URL, DB_CHEM_11_URL, DB_CHEM_12_URL,
    DB_MATH_11_URL, DB_MATH_12_URL, DB_BIO_11_URL, DB_BIO_12_URL
    QPAPER_DB_SSLROOTCERT   optional CA certificate path (verify-full)
    QPAPER_DB_SSLMODE       optional, default "require"
"""

from __future__ import annotations

import os
import re
import threading
from typing import Any

from django.core.cache import cache

BANKS = {
    "PHY_11": ("Physics", "11"), "PHY_12": ("Physics", "12"),
    "CHEM_11": ("Chemistry", "11"), "CHEM_12": ("Chemistry", "12"),
    "MATH_11": ("Mathematics", "11"), "MATH_12": ("Mathematics", "12"),
    "BIO_11": ("Biology", "11"), "BIO_12": ("Biology", "12"),
}
SUBJECT_STEM = {"physics": "PHY", "chemistry": "CHEM", "mathematics": "MATH", "biology": "BIO"}
CACHE_SECONDS = 30 * 60
QUESTION_COLUMNS = "id, chapter, topic, q_type, question, opt_a, opt_b, opt_c, opt_d, solution_text, source, year"
_WRITE_WORDS = re.compile(
    r"\b(insert|update|delete|merge|alter|drop|create|truncate|grant|revoke|comment|copy|vacuum|reindex|lock|call|do|"
    r"set\s+role|refresh)\b", re.I,
)
_IMG = re.compile(r"\{\{IMG::[^}]*\}\}")


class ReadOnlyViolation(Exception):
    pass


def assert_read_only(sql: str) -> None:
    """Raises unless sql is a single SELECT (or WITH ... SELECT)."""
    s = sql.strip().rstrip(";").strip()
    if not re.match(r"^(select|with)\b", s, re.I):
        raise ReadOnlyViolation("Only SELECT is allowed on the question banks.")
    if ";" in s:
        raise ReadOnlyViolation("One statement at a time.")
    if _WRITE_WORDS.search(re.sub(r"'[^']*'", "''", s)):
        raise ReadOnlyViolation("The question banks are read-only.")


def bank_url(key: str) -> str:
    return os.environ.get(f"DB_{key}_URL", "").strip()


def configured(key: str) -> bool:
    return bool(bank_url(key))


def _ssl() -> dict[str, str]:
    ca = os.environ.get("QPAPER_DB_SSLROOTCERT", "").strip()
    if ca:
        return {"sslmode": "verify-full", "sslrootcert": ca}
    return {"sslmode": os.environ.get("QPAPER_DB_SSLMODE", "require")}


_pools: dict[str, Any] = {}
_lock = threading.Lock()


def _pool(key: str):
    from psycopg_pool import ConnectionPool

    def configure(conn):
        conn.read_only = True
        conn.autocommit = False

    return ConnectionPool(
        bank_url(key), min_size=0, max_size=3, kwargs={**_ssl(), "connect_timeout": 20},
        configure=configure, open=True, timeout=30,
    )


def query(key: str, sql: str, params: tuple | list = ()) -> list[dict]:
    """Run one SELECT on a bank and return rows as dicts."""
    from psycopg.rows import dict_row

    assert_read_only(sql)
    if not configured(key):
        raise LookupError(f"Question bank {key} is not configured. Add DB_{key}_URL to backend/.env.")
    with _lock:
        pool = _pools.get(key) or _pools.setdefault(key, _pool(key))
    with pool.connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        conn.rollback()
    return rows


def syllabus(subject: str) -> dict:
    """Chapters with question counts, per class, for one subject (read from the banks)."""
    stem = SUBJECT_STEM.get(subject.strip().lower())
    if not stem:
        raise LookupError("Unknown subject.")
    classes = []
    for klass in ("11", "12"):
        key = f"{stem}_{klass}"
        block = {"klass": klass, "configured": configured(key), "chapters": []}
        if block["configured"]:
            ck = f"bank-syllabus:{key}"
            rows = cache.get(ck)
            if rows is None:
                rows = query(key, "SELECT chapter, topic, count(*)::int AS n FROM public.questions "
                                  "GROUP BY chapter, topic ORDER BY chapter, topic")
                cache.set(ck, rows, CACHE_SECONDS)
            by_ch: dict[str, dict] = {}
            for r in rows:
                ch = (r["chapter"] or "").strip()
                if not ch:
                    continue
                c = by_ch.setdefault(ch, {"bank": key, "chapter": ch, "count": 0, "topics": []})
                c["count"] += r["n"]
                if r["topic"]:
                    c["topics"].append({"topic": r["topic"].strip(), "count": r["n"]})
            block["chapters"] = list(by_ch.values())
        classes.append(block)
    return {"subject": subject, "classes": classes}


def chapter_questions(key: str, chapter: str, limit: int = 200) -> list[dict]:
    """Questions of one chapter of one bank (first `limit`), as plain fields."""
    if key not in BANKS:
        raise LookupError("Unknown question bank.")
    rows = query(
        key,
        f"SELECT {QUESTION_COLUMNS} FROM public.questions WHERE btrim(chapter) = %s ORDER BY created_at, id LIMIT %s",
        (chapter.strip(), limit),
    )
    out = []
    for r in rows:
        opts = [(r.get(k) or "") for k in ("opt_a", "opt_b", "opt_c", "opt_d")]
        out.append({
            "id": str(r["id"]),
            "chapter": (r.get("chapter") or "").strip(),
            "topic": (r.get("topic") or "").strip(),
            "q_type": r.get("q_type") or "",
            # pictures are not shown yet; their markers are removed from the text
            "text": _IMG.sub("", r.get("question") or "").strip(),
            "options": [_IMG.sub("", o).strip() for o in opts if o and o.strip()],
            "solution": _IMG.sub("", r.get("solution_text") or "").strip(),
            "source": r.get("source") or "",
            "year": r.get("year"),
        })
    return out
