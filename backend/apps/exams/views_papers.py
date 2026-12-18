"""Question papers (/api/question-papers/*) and Paper Studio (/api/paper-studio/*) endpoints."""
from __future__ import annotations

import functools
import json
import logging
import math
import random
import re
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.core.serializers.json import DjangoJSONEncoder
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import make_role_permission
from apps.exams import question_pools as qp
from apps.exams.models import PaperStudioDoc
from apps.exams.question_engine import generate_exam_suite, search_questions, subject_meta
from apps.workers.engines.omr_ocr import evaluate_omr_submission

logger = logging.getLogger(__name__)
DICT_SCHEMA = {"200": serializers.DictField()}
IsPaperStaff = make_role_permission("TEACHER", "HOD", "ADMIN", "PRINCIPAL", "EXAM_DEPARTMENT")
IsPaperStudioUser = make_role_permission("TEACHER", "HOD", "ADMIN", "PRINCIPAL")
GENERATED_KIND = "generated_papers"


def _jsonable(value: Any) -> Any:
    """Round-trip through DjangoJSONEncoder so DB values (UUID/Decimal/datetime) fit a JSONField."""
    return json.loads(json.dumps(value, cls=DjangoJSONEncoder))


def _pool_errors(view_fn):
    @functools.wraps(view_fn)
    def wrapper(self, request, *args, **kwargs):
        try:
            return view_fn(self, request, *args, **kwargs)
        except qp.QuestionPoolNotConfigured as exc:
            return Response({"error": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except Exception as exc:  # noqa: BLE001 - external DB failures map to 500 like Express
            logger.exception("Question pool request failed")
            return Response({"error": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    return wrapper


# ---------------------------------------------------------------------------
# /api/question-papers/*
# ---------------------------------------------------------------------------


class PoolsHealthView(APIView):
    permission_classes = (IsPaperStaff,)

    @extend_schema(responses=DICT_SCHEMA, tags=["question-papers"])
    def get(self, request):
        return Response({"success": True, "pools": qp.pool_health()})


class QuestionMetaView(APIView):
    permission_classes = (IsPaperStaff,)

    @extend_schema(responses=DICT_SCHEMA, tags=["question-papers"])
    @_pool_errors
    def get(self, request):
        subject = request.query_params.get("subject") or "PHYSICS"
        klass = request.query_params.get("klass") or "11"
        return Response({"success": True, "meta": subject_meta(subject, klass)})


class QuestionSearchView(APIView):
    permission_classes = (IsPaperStaff,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["question-papers"])
    @_pool_errors
    def post(self, request):
        d = request.data
        result = search_questions(d.get("subject") or "PHYSICS", str(d.get("klass") or "11"), d)
        return Response({"success": True, **result})


class GeneratePaperView(APIView):
    permission_classes = (IsPaperStaff,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["question-papers"])
    @_pool_errors
    def post(self, request):
        bp = request.data
        if not bp.get("title") or not isinstance(bp.get("subjects"), list) or not bp["subjects"]:
            return Response(
                {"error": "Exam title and at least one subject configuration are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        suite = _jsonable(generate_exam_suite(dict(bp)))
        # Persist in Postgres (not local disk) so saved papers survive Render redeploys.
        PaperStudioDoc.objects.update_or_create(
            composite_key=f"{GENERATED_KIND}:{suite['examId']}",
            defaults={"kind": GENERATED_KIND, "doc_id": suite["examId"], "data": suite, "updated_by": request.user.id},
        )
        return Response({"success": True, "examSuite": suite})


class EvaluateOmrView(APIView):
    permission_classes = (IsPaperStaff,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["question-papers"])
    def post(self, request):
        try:
            result = evaluate_omr_submission(dict(request.data))
        except (TypeError, ValueError) as exc:
            return Response({"error": f"Invalid OMR payload: {exc}"}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"success": True, "result": result})


class SavedPapersView(APIView):
    permission_classes = (IsPaperStaff,)

    @extend_schema(responses=DICT_SCHEMA, tags=["question-papers"])
    def get(self, request):
        papers = []
        for doc in PaperStudioDoc.objects.filter(kind=GENERATED_KIND).order_by("-updated_at")[:30]:
            d = doc.data or {}
            papers.append({k: d.get(k) for k in (
                "examId", "title", "pattern", "academicYear", "totalQuestions", "totalMarks", "durationMinutes", "createdAt",
            )})
        papers.sort(key=lambda p: p.get("createdAt") or "", reverse=True)
        return Response({"success": True, "papers": papers})


class SavedPaperDetailView(APIView):
    permission_classes = (IsPaperStaff,)

    @extend_schema(responses=DICT_SCHEMA, tags=["question-papers"])
    def get(self, request, exam_id: str):
        doc = PaperStudioDoc.objects.filter(kind=GENERATED_KIND, doc_id=exam_id).first()
        if not doc:
            return Response({"error": "Exam paper not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"success": True, "examSuite": doc.data})


# ---------------------------------------------------------------------------
# /api/paper-studio/* — shared document store
# ---------------------------------------------------------------------------

STORE_KINDS = ("questions", "papers", "documents")


class PaperStudioStoreListView(APIView):
    permission_classes = (IsPaperStudioUser,)

    @extend_schema(responses={"200": serializers.ListField()}, tags=["paper-studio"])
    def get(self, request, kind: str):
        if kind not in STORE_KINDS:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(list(PaperStudioDoc.objects.filter(kind=kind).order_by("-updated_at").values_list("data", flat=True)))


class PaperStudioStoreDetailView(APIView):
    permission_classes = (IsPaperStudioUser,)

    @extend_schema(responses=DICT_SCHEMA, tags=["paper-studio"])
    def get(self, request, kind: str, doc_id: str):
        if kind not in STORE_KINDS:
            return Response(status=status.HTTP_404_NOT_FOUND)
        doc = PaperStudioDoc.objects.filter(kind=kind, doc_id=doc_id).first()
        return Response(doc.data if doc else None)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["paper-studio"])
    def put(self, request, kind: str, doc_id: str):
        if kind not in STORE_KINDS or not isinstance(request.data, dict):
            return Response(status=status.HTTP_400_BAD_REQUEST)
        PaperStudioDoc.objects.update_or_create(
            composite_key=f"{kind}:{doc_id}",
            defaults={"kind": kind, "doc_id": doc_id, "data": {**request.data, "id": doc_id}, "updated_by": request.user.id},
        )
        return Response({"success": True})

    @extend_schema(responses=DICT_SCHEMA, tags=["paper-studio"])
    def delete(self, request, kind: str, doc_id: str):
        if kind not in STORE_KINDS:
            return Response(status=status.HTTP_404_NOT_FOUND)
        PaperStudioDoc.objects.filter(kind=kind, doc_id=doc_id).delete()
        return Response({"success": True})


# ---------------------------------------------------------------------------
# /api/paper-studio/* — question databases (row -> question, same rules as the Python/TS versions)
# ---------------------------------------------------------------------------

SOURCES = [
    {"key": "math_11", "subject": "Mathematics", "klass": "11", "pool": "MATH_11"},
    {"key": "math_12", "subject": "Mathematics", "klass": "12", "pool": "MATH_12"},
    {"key": "bio_12", "subject": "Biology", "klass": "12", "pool": "BIO_12"},
    {"key": "bio_11", "subject": "Biology", "klass": "11", "pool": "BIO_11"},
    {"key": "phy_11", "subject": "Physics", "klass": "11", "pool": "PHY_11"},
    {"key": "phy_12", "subject": "Physics", "klass": "12", "pool": "PHY_12"},
    {"key": "chem_11", "subject": "Chemistry", "klass": "11", "pool": "CHEM_11"},
    {"key": "chem_12", "subject": "Chemistry", "klass": "12", "pool": "CHEM_12"},
]
BY_KEY = {s["key"]: s for s in SOURCES}
NOT_TF = "(q_type IS NULL OR (q_type NOT ILIKE %s AND q_type NOT ILIKE %s))"
NOT_TF_PARAMS = ["%true%", "%false%"]
MEMO_TTL = 300

MARKERS = re.compile(r"\[(?:QPV|QBP)_[A-Za-z0-9_]+:[^\]]*\]|\[(?:QPV_|QBP_)?DIFFICULTY:\s*[^\]]+\]", re.I)
LEAD_NUM = re.compile(r"^\s*(?:Q\.?\s*)?\d{1,3}\s*[.)]\s+(?=\S)")
DIFF_TAG = re.compile(r"\s*\((?:easy|medium|hard)\)\s*$", re.I)
IMG_SRC = re.compile(
    r"\{\{IMG::\s*([^}\s]+)\s*\}\}|\[DIAGRAM:\s*(https?://[^\]\s]+)\s*\]|!\[[^\]]*\]\((https?://[^)\s]+)\)"
    r"|<img[^>]*?src=[\"']([^\"']+)[\"'][^>]*>",
    re.I,
)
OK_URL = re.compile(r"^(https?://|data:)")
DIFF_IN_TEXT = re.compile(r"\[(?:QBP_|QPV_)?DIFFICULTY:\s*(easy|medium|hard)\s*\]|\((easy|medium|hard)\)\s*$", re.I)
OPTION_KEYS = ("opt_a", "opt_b", "opt_c", "opt_d", "option_a", "option_b", "option_c", "option_d")


class UnknownDatabase(Exception):
    pass


def _clean(s: Any) -> str:
    return DIFF_TAG.sub("", MARKERS.sub("", str(s if s is not None else ""))).strip()


def _has_img(t: Any) -> bool:
    return bool(IMG_SRC.search(str(t if t is not None else "")))


def _fig(url: Any) -> list[dict]:
    u = str(url if url is not None else "").strip()
    return [{"src": u, "width": 70, "labels": []}] if OK_URL.match(u) else []


def _split_imgs(text: str, width: int = 70) -> tuple[str, list[dict]]:
    figs: list[dict] = []

    def repl(m: re.Match) -> str:
        url = next((g for g in m.groups() if g), None)
        if url and OK_URL.match(url):
            figs.append({"src": url, "width": width, "labels": []})
        return " "

    out = IMG_SRC.sub(repl, str(text or ""))
    return re.sub(r"[ \t]{2,}", " ", out).strip(), figs


def _options(r: dict) -> list[str]:
    for keys in (("opt_a", "opt_b", "opt_c", "opt_d"), ("option_a", "option_b", "option_c", "option_d")):
        vals = [r.get(k) for k in keys]
        if any(vals):
            return [_clean(v) for v in vals if v is not None and v != ""]
    for k in ("options", "options_json"):
        v = r.get(k)
        if isinstance(v, str):
            try:
                v = json.loads(v)
            except ValueError:
                v = None
        if isinstance(v, list) and v:
            return [_clean(x.get("text") if isinstance(x, dict) else x) for x in v]
    return []


def _answer_idx(raw: Any, n: int) -> list[int]:
    out: list[int] = []
    for tok in re.findall(r"[A-Da-d]|[1-4]", re.sub(r"option", "", str(raw if raw is not None else ""), flags=re.I)):
        i = "abcd".index(tok.lower()) if tok.isalpha() else int(tok) - 1
        if 0 <= i < n and i not in out:
            out.append(i)
    return sorted(out)


def _difficulty(r: dict) -> str:
    for k in ("difficulty", "level"):
        v = str(r.get(k) or "").strip().lower()[:3]
        if v == "eas":
            return "easy"
        if v == "med":
            return "medium"
        if v == "har":
            return "hard"
    for k in ("solution_text", "question"):
        m = DIFF_IN_TEXT.search(str(r.get(k) or ""))
        if m:
            return (m.group(1) or m.group(2)).lower()
    return ""


def _category(r: dict, numerical: bool) -> str:
    t, txt = str(r.get("q_type") or "").lower(), str(r.get("question") or "")
    mk = re.search(r"\[QBP_TYPE:(statement_based|match|true_false)\]", str(r.get("solution_text") or ""), re.I)
    marker = mk.group(1).lower() if mk else ""
    if numerical:
        return "numerical"
    if "assert" in t or r.get("assertion") or re.search(r"Assertion\s*(?:\(A\))?\s*[:\-]", txt, re.I):
        return "ar"
    if "match" in t or marker == "match" or r.get("column_a") or re.search(r"Column\s*(?:I|1|A)\b|Match the following", txt, re.I):
        return "match"
    if "statement" in t or marker == "statement_based" or re.search(r"Statement\s*(?:I|1)\b", txt, re.I):
        return "stmt"
    if str(r.get("image_url") or "").strip() or "diagram" in t or _has_img(txt):
        return "diag"
    if any(_has_img(r.get(k)) for k in OPTION_KEYS):
        return "diag"
    return "mcq"


def to_question(r: dict, src: dict) -> dict:
    opts = _options(r)
    qtype = str(r.get("q_type") or "").lower()
    numerical = "numer" in qtype or "integer" in qtype or not opts
    text, text_figs = _split_imgs(LEAD_NUM.sub("", _clean(r.get("question")), count=1))
    sol, sol_figs = _split_imgs(_clean(r.get("solution_text")))
    opt_objs = []
    for t in ([] if numerical else opts[:4]):
        ot, of = _split_imgs(t, 90)
        opt_objs.append({"text": ot, "images": of})
    main = str(r.get("image_url") or "").strip()
    return {
        "category": _category(r, numerical),
        "difficulty": _difficulty(r),
        "klass": src["klass"],
        "id": f"db_{src['key']}_{r.get('id')}",
        "source": {"db": src["key"], "id": str(r.get("id"))},
        "subject": r.get("subject") or src["subject"],
        "chapter": r.get("chapter") or "",
        "topic": r.get("topic") or "",
        "type": "NUMERICAL" if numerical else "MCQ",
        "text": text,
        "images": _fig(main) + [f for f in text_figs if f["src"] != main],
        "options": opt_objs,
        "answer": [] if numerical else _answer_idx(r.get("correct_option") or r.get("answer"), len(opt_objs)),
        "numAnswer": str(r.get("num_answer") or r.get("correct_option") or "") if numerical else "",
        "solution": sol,
        "solutionImages": _fig(r.get("solution_image_url")) + sol_figs,
        "lockOptions": False,
        "createdAt": 0,
    }


def _dbq(key: str, sql: str, params: list[Any] | None = None) -> list[dict]:
    src = BY_KEY.get(key)
    if not src:
        raise UnknownDatabase()
    return qp.run(src["pool"], sql, params or [])


def _chapters(key: str) -> list[dict]:
    rows = _dbq(key, f"SELECT chapter, count(*) AS n FROM public.questions WHERE {NOT_TF} GROUP BY chapter ORDER BY chapter", NOT_TF_PARAMS)
    return [{"chapter": r["chapter"] or "", "count": int(r["n"])} for r in rows]


def _fetch_qs(key: str, chapter: str, topics: list[str], limit: int, rand: bool, search: str = "") -> list[dict]:
    where, params = [NOT_TF, "lower(chapter) = lower(%s)"], [*NOT_TF_PARAMS, chapter]
    if topics:
        where.append("topic = ANY(%s::text[])")
        params.append(list(topics))
    if search:
        where.append("question ILIKE %s")
        params.append(f"%{search}%")
    order = "random()" if rand else "id"
    rows = _dbq(key, f"SELECT * FROM public.questions WHERE {' AND '.join(where)} ORDER BY {order} LIMIT {max(1, int(limit))}", params)
    return [to_question(r, BY_KEY[key]) for r in rows]


def _int_param(raw: Any, default: int, lo: int, hi: int | None = None) -> int:
    try:
        v = int(float(raw)) if raw not in (None, "") else default
    except (TypeError, ValueError):
        v = default
    v = v or default
    v = max(lo, v)
    return min(hi, v) if hi is not None else v


def _studio_errors(memo: bool = False):
    """Map pool errors to {detail} like the Express error handler; optionally memoize GETs for 5 minutes."""

    def deco(view_fn):
        @functools.wraps(view_fn)
        def wrapper(self, request, *args, **kwargs):
            cache_key = f"ps-memo:{request.get_full_path()}" if memo else None
            if cache_key:
                hit = cache.get(cache_key)
                if hit is not None:
                    resp = Response(hit)
                    resp["X-Cache"] = "hit"
                    return resp
            try:
                resp = view_fn(self, request, *args, **kwargs)
            except UnknownDatabase:
                return Response({"detail": "Unknown database."}, status=status.HTTP_404_NOT_FOUND)
            except qp.QuestionPoolNotConfigured as exc:
                return Response({"detail": f"Database error: {exc}"}, status=status.HTTP_502_BAD_GATEWAY)
            except Exception as exc:  # noqa: BLE001
                logger.exception("Paper Studio DB request failed")
                return Response({"detail": f"Database error: {exc}"}, status=status.HTTP_502_BAD_GATEWAY)
            if cache_key and resp.status_code == 200:
                cache.set(cache_key, resp.data, MEMO_TTL)
            return resp

        return wrapper

    return deco


class PaperStudioSourcesView(APIView):
    permission_classes = (IsPaperStudioUser,)

    @extend_schema(responses={"200": serializers.ListField()}, tags=["paper-studio"])
    def get(self, request):
        return Response([
            {
                "key": s["key"], "subject": s["subject"], "klass": s["klass"],
                "label": f"{s['subject']} · Class {s['klass']}",
                "configured": f"qp_{s['pool'].lower()}" in settings.DATABASES,
            }
            for s in SOURCES
        ])


class PaperStudioChaptersView(APIView):
    permission_classes = (IsPaperStudioUser,)

    @extend_schema(responses={"200": serializers.ListField()}, tags=["paper-studio"])
    @_studio_errors(memo=True)
    def get(self, request, key: str):
        return Response(_chapters(key))


class PaperStudioQuestionsView(APIView):
    permission_classes = (IsPaperStudioUser,)

    @extend_schema(responses=DICT_SCHEMA, tags=["paper-studio"])
    @_studio_errors(memo=True)
    def get(self, request, key: str):
        qp_ = request.query_params
        limit = _int_param(qp_.get("limit"), 50, 1, 200)
        offset = max(0, _int_param(qp_.get("offset"), 0, 0))
        where, params = [NOT_TF], list(NOT_TF_PARAMS)
        if qp_.get("chapter"):
            where.append("lower(chapter) = lower(%s)")
            params.append(qp_["chapter"])
        if qp_.get("search"):
            where.append("question ILIKE %s")
            params.append(f"%{qp_['search']}%")
        w = " AND ".join(where)
        total = int(_dbq(key, f"SELECT count(*) AS n FROM public.questions WHERE {w}", params)[0]["n"])
        rows = _dbq(key, f"SELECT * FROM public.questions WHERE {w} ORDER BY chapter, id LIMIT {limit} OFFSET {offset}", params)
        return Response({"total": total, "questions": [to_question(r, BY_KEY[key]) for r in rows]})


def _keys_for(subject: str, klass: str) -> list[str]:
    s = (subject or "").lower()
    if "math" in s:
        stem = "math"
    elif "phys" in s:
        stem = "phy"
    elif "chem" in s:
        stem = "chem"
    elif s[:3] in ("bio", "bot", "zoo"):
        stem = "bio"
    else:
        return []
    classes = [klass] if klass in ("11", "12") else ["11", "12"]
    return [f"{stem}_{c}" for c in classes if f"{stem}_{c}" in BY_KEY]


class PaperStudioWizardChaptersView(APIView):
    permission_classes = (IsPaperStudioUser,)

    @extend_schema(responses={"200": serializers.ListField()}, tags=["paper-studio"])
    @_studio_errors(memo=True)
    def get(self, request):
        out, last_err, ok = [], None, 0
        for key in _keys_for(request.query_params.get("subject", ""), request.query_params.get("klass", "Both")):
            try:  # one class database being down should not hide the other
                out.extend({**c, "db": key, "klass": BY_KEY[key]["klass"]} for c in _chapters(key))
                ok += 1
            except Exception as exc:  # noqa: BLE001
                last_err = exc
        if not ok and last_err:
            raise last_err
        return Response(out)


class PaperStudioWizardTopicsView(APIView):
    permission_classes = (IsPaperStudioUser,)

    @extend_schema(request=serializers.DictField(), responses={"200": serializers.ListField()}, tags=["paper-studio"])
    @_studio_errors()
    def post(self, request):
        by_db: dict[str, list[str]] = {}
        for p in request.data.get("picks") or []:
            by_db.setdefault(p.get("db"), []).append(str(p.get("chapter")).lower())
        out = []
        for key, chs in by_db.items():
            rows = _dbq(
                key,
                f"SELECT chapter, topic, count(*) AS n FROM public.questions WHERE {NOT_TF} "
                "AND lower(chapter) = ANY(%s::text[]) GROUP BY chapter, topic ORDER BY chapter, topic",
                [*NOT_TF_PARAMS, chs],
            )
            out.extend({"db": key, "chapter": r["chapter"] or "", "topic": r["topic"] or "", "count": int(r["n"])} for r in rows)
        return Response(out)


class PaperStudioWizardBrowseView(APIView):
    permission_classes = (IsPaperStudioUser,)

    @extend_schema(request=serializers.DictField(), responses={"200": serializers.ListField()}, tags=["paper-studio"])
    @_studio_errors()
    def post(self, request):
        d = request.data
        out = []
        for p in d.get("picks") or []:
            out.extend(_fetch_qs(p.get("db"), p.get("chapter"), d.get("topics") or [], 150, False, d.get("search") or ""))
        return Response(out)


class PaperStudioTestsBankView(APIView):
    permission_classes = (IsPaperStudioUser,)

    @extend_schema(responses=DICT_SCHEMA, tags=["paper-studio"])
    @_studio_errors(memo=True)
    def get(self, request):
        q = request.query_params
        db, chapter, mode, value = q.get("db"), q.get("chapter") or "", q.get("mode") or "all", q.get("value") or ""
        if mode not in ("all", "topic", "type", "difficulty", "random"):
            return Response({"detail": "bad mode"}, status=status.HTTP_400_BAD_REQUEST)
        limit = _int_param(q.get("limit"), 50, 1, 200)
        offset = max(0, _int_param(q.get("offset"), 0, 0))
        if db not in BY_KEY:
            return Response({"detail": "Unknown database."}, status=status.HTTP_404_NOT_FOUND)
        if mode == "random":
            qs = _fetch_qs(db, chapter, [], limit, True)
            return Response({"total": len(qs), "questions": qs})
        qs = _fetch_qs(db, chapter, [value] if (mode == "topic" and value) else [], 1000, False)
        if mode == "type" and value:
            qs = [x for x in qs if x["category"] == value]
        elif mode == "difficulty" and value:
            qs = [x for x in qs if (x["difficulty"] or "medium") == value]
        return Response({"total": len(qs), "questions": qs[offset : offset + limit]})


def _split(n: int, weights: dict[str, float]) -> dict[str, int]:
    tot = sum(weights.values()) or 1
    raw = {k: n * w / tot for k, w in weights.items()}
    out = {k: math.floor(v) for k, v in raw.items()}
    left = n - sum(out.values())
    for k in sorted(raw, key=lambda k: raw[k] - out[k], reverse=True)[:left]:
        out[k] += 1
    return out


def _positive(o: Any) -> dict[str, float]:
    result = {}
    for k, v in (o or {}).items():
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if f > 0:
            result[k] = f
    return result


class PaperStudioAutofetchView(APIView):
    permission_classes = (IsPaperStudioUser,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["paper-studio"])
    @_studio_errors()
    def post(self, request):
        d = request.data or {}
        topics = d.get("topics") or []
        type_w, diff_w = _positive(d.get("types")), _positive(d.get("difficulty"))
        picked, short = [], []
        for qu in d.get("picks") or []:
            n = _int_param(qu.get("count"), 0, 0)
            if n <= 0:
                continue
            cand = _fetch_qs(qu.get("db"), qu.get("chapter"), topics, max(40, n * 8), True)
            if type_w:
                filtered = [q for q in cand if q["category"] in type_w]
                if filtered:
                    cand = filtered
            tq = _split(n, type_w) if type_w else {}
            dq = _split(n, diff_w) if diff_w else {}
            chosen, chosen_ids, tc, dc = [], set(), {}, {}
            for strict in (True, False):
                for q in cand:
                    if len(chosen) >= n or q["id"] in chosen_ids:
                        continue
                    t, dd = q["category"], q["difficulty"] or "medium"
                    if strict and ((tq and tc.get(t, 0) >= tq.get(t, 0)) or (dq and dd in dq and dc.get(dd, 0) >= dq[dd])):
                        continue
                    chosen.append(q)
                    chosen_ids.add(q["id"])
                    tc[t] = tc.get(t, 0) + 1
                    dc[dd] = dc.get(dd, 0) + 1
            random.shuffle(chosen)
            picked.extend(chosen)
            if len(chosen) < n:
                short.append({"chapter": qu.get("chapter"), "wanted": n, "got": len(chosen)})
        return Response({"questions": picked, "short": short})
