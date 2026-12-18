"""Question-paper suite generator (P/Q/R/S sets) ported from questionPaperEngine.ts."""
from __future__ import annotations

import random
import string
import time
from datetime import datetime, timezone as dt_timezone
from typing import Any

from apps.exams import question_pools as qp

SET_CODES = ("P", "Q", "R", "S")


def _b36(n: int) -> str:
    chars = string.digits + string.ascii_uppercase
    out = ""
    while n:
        n, r = divmod(n, 36)
        out = chars[r] + out
    return out or "0"


def subject_meta(subject: str, klass: str) -> dict[str, Any]:
    key = qp.pool_key(subject, klass)
    rows = qp.run(
        key,
        """
        SELECT chapter,
               count(*) AS total_questions,
               count(*) FILTER (WHERE q_type = 'mcq' OR q_type = 'MCQ' OR q_type IS NULL) AS mcq_count,
               count(*) FILTER (WHERE q_type ILIKE %s OR q_type ILIKE %s) AS numeric_count,
               count(*) FILTER (WHERE q_type ILIKE %s) AS match_count,
               count(*) FILTER (WHERE q_type ILIKE %s) AS assertion_count,
               ARRAY_AGG(DISTINCT topic) FILTER (WHERE topic IS NOT NULL AND topic <> '') AS topics
        FROM questions
        WHERE chapter IS NOT NULL AND chapter <> ''
        GROUP BY chapter
        ORDER BY chapter ASC
        """,
        ["%numeric%", "%integer%", "%match%", "%assertion%"],
    )
    return {
        "poolKey": key,
        "subject": subject,
        "klass": klass,
        "chapters": [
            {
                "chapter": r["chapter"],
                "totalQuestions": int(r["total_questions"] or 0),
                "mcqCount": int(r["mcq_count"] or 0),
                "numericCount": int(r["numeric_count"] or 0),
                "matchCount": int(r["match_count"] or 0),
                "assertionCount": int(r["assertion_count"] or 0),
                "topics": list(r["topics"] or [])[:15],
            }
            for r in rows
        ],
    }


def search_questions(subject: str, klass: str, opts: dict[str, Any]) -> dict[str, Any]:
    key = qp.pool_key(subject, klass)
    conds, params = ["1=1"], []
    if opts.get("chapter"):
        conds.append("chapter = %s")
        params.append(opts["chapter"])
    if opts.get("topic"):
        conds.append("topic ILIKE %s")
        params.append(f"%{opts['topic']}%")
    if opts.get("qType"):
        conds.append("q_type ILIKE %s")
        params.append(f"%{opts['qType']}%")
    if opts.get("keyword"):
        conds.append("(question ILIKE %s OR chapter ILIKE %s)")
        params += [f"%{opts['keyword']}%"] * 2
    if opts.get("examTag"):
        conds.append("%s = ANY(exams)")
        params.append(opts["examTag"])
    limit = max(1, min(200, int(opts.get("limit") or 50)))
    offset = max(0, int(opts.get("offset") or 0))
    where = " AND ".join(conds)
    total = int(qp.run(key, f"SELECT count(*) AS total FROM questions WHERE {where}", params)[0]["total"])
    rows = qp.run(
        key,
        f"SELECT * FROM questions WHERE {where} ORDER BY created_at DESC NULLS LAST, id ASC LIMIT {limit} OFFSET {offset}",
        params,
    )
    return {"total": total, "limit": limit, "offset": offset, "poolKey": key, "questions": rows}


def _permute(questions: list[dict], set_code: str) -> list[dict]:
    if set_code == "P" or len(questions) <= 1:
        return list(questions)
    if set_code == "Q":
        odds = [q for i, q in enumerate(questions) if i % 2 == 1]
        evens = [q for i, q in enumerate(questions) if i % 2 == 0]
        return odds + list(reversed(evens))
    if set_code == "R":
        out: list[dict] = []
        for i in range(0, len(questions), 4):
            out.extend(reversed(questions[i : i + 4]))
        return list(reversed(out))
    mid = len(questions) // 2
    return questions[mid:] + questions[:mid]


def _shuffle_options(q: dict) -> tuple[str, str, str, str, str]:
    orig = [(k, str(q.get(f"opt_{k.lower()}") or "")) for k in "ABCD"]
    present = [o for o in orig if o[1].strip()]
    correct = str(q.get("correct_option") or "A").upper().strip()
    if len(present) < 4:
        return orig[0][1], orig[1][1], orig[2][1], orig[3][1], correct
    correct_item = next((o for o in present if o[0] == correct), present[0])
    shuffled = random.sample(present, len(present))
    new_correct = "ABCD"[shuffled.index(correct_item)]
    return shuffled[0][1], shuffled[1][1], shuffled[2][1], shuffled[3][1], new_correct


def generate_exam_suite(bp: dict[str, Any]) -> dict[str, Any]:
    subjects = bp.get("subjects") or []
    institution = bp.get("institutionName") or "DEMO ERP"
    academic_year = bp.get("academicYear") or "2026-2027"
    exam_id = f"EXAM-{_b36(int(time.time() * 1000))}-{''.join(random.choices(string.ascii_uppercase + string.digits, k=4))}"
    default_instructions = [
        "Write your Roll Number clearly in the box provided and darken the corresponding bubbles on the OMR sheet.",
        "Each correct answer carries marks specified in the section header. Negative marking will be applied as "
        f"configured ({(subjects[0].get('negativeMarks') if subjects else 0) or 0} marks deducted per wrong response).",
        "Darken only ONE bubble per question on the OMR Answer Sheet using Blue / Black Ball Point Pen.",
        "No rough work is permitted on the OMR Answer Sheet. Use the blank pages at the end of this booklet.",
        "Use of calculators, log tables, smart watches, or mobile devices is strictly prohibited.",
    ]
    instructions = bp.get("instructions") or default_instructions
    selected_ids = bp.get("selectedQuestionIds") or {}

    base_sections: list[tuple[dict, list[dict]]] = []
    for cfg in subjects:
        subject, klass = str(cfg.get("subject") or ""), str(cfg.get("klass") or "11")
        key = qp.pool_key(subject, klass)
        explicit = selected_ids.get(f"{subject.upper()}_{klass}") or []
        if explicit:
            rows = qp.run(key, "SELECT * FROM questions WHERE id::text = ANY(%s::text[])", [[str(i) for i in explicit]])
        else:
            count = max(1, min(500, int(cfg.get("questionCount") or 15)))
            chapters = cfg.get("chapters") or []
            if chapters:
                rows = qp.run(key, f"SELECT * FROM questions WHERE chapter = ANY(%s::text[]) ORDER BY RANDOM() LIMIT {count}", [list(chapters)])
            else:
                rows = qp.run(key, f"SELECT * FROM questions ORDER BY RANDOM() LIMIT {count}")
        base_sections.append((cfg, rows))

    total_questions = sum(len(rows) for _, rows in base_sections)
    total_marks = sum(len(rows) * float(cfg.get("marksPerQuestion") or 1) for cfg, rows in base_sections)

    sets: dict[str, dict] = {}
    for code in SET_CODES:
        q_num = 1
        sections, answer_key, solutions = [], {}, []
        for cfg, rows in base_sections:
            processed = []
            for raw in _permute(rows, code):
                opt_a, opt_b, opt_c, opt_d = (str(raw.get(f"opt_{c}") or "") for c in "abcd")
                correct = str(raw.get("correct_option") or "A").upper().strip()
                if bp.get("shuffleOptions") and code != "P":
                    opt_a, opt_b, opt_c, opt_d, correct = _shuffle_options(raw)
                solution = raw.get("solution_text") or f"The correct option is ({correct})."
                q = {
                    "id": f"{code}-{q_num}-{raw.get('id')}",
                    "originalId": raw.get("id"),
                    "qNumber": q_num,
                    "subject": raw.get("subject") or cfg.get("subject"),
                    "klass": raw.get("klass") or cfg.get("klass"),
                    "chapter": raw.get("chapter") or "General",
                    "topic": raw.get("topic"),
                    "qType": raw.get("q_type") or "MCQ",
                    "question": raw.get("question") or "",
                    "optA": opt_a, "optB": opt_b, "optC": opt_c, "optD": opt_d,
                    "correctOption": correct,
                    "solutionText": solution,
                    "marks": cfg.get("marksPerQuestion"),
                    "negativeMarks": cfg.get("negativeMarks"),
                    "assertion": raw.get("assertion"),
                    "reason": raw.get("reason"),
                    "columnA": raw.get("column_a"),
                    "columnB": raw.get("column_b"),
                    "matchOptions": raw.get("match_options"),
                    "numAnswer": raw.get("num_answer"),
                }
                processed.append(q)
                answer_key[q_num] = correct
                solutions.append({
                    "qNumber": q_num, "subject": q["subject"], "chapter": q["chapter"],
                    "correctOption": correct, "solutionText": solution,
                })
                q_num += 1
            first = processed[0]["qNumber"] if processed else 1
            last = processed[-1]["qNumber"] if processed else 1
            sections.append({
                "name": f"SECTION - {str(cfg.get('subject') or '').upper()} (Class {cfg.get('klass')})",
                "subject": cfg.get("subject"),
                "instructions": f"Questions {first} to {last}. Each question carries {cfg.get('marksPerQuestion')} mark(s).",
                "questions": processed,
            })
        sets[code] = {
            "setCode": code, "title": bp.get("title"), "institutionName": institution, "academicYear": academic_year,
            "durationMinutes": bp.get("durationMinutes") or 180, "totalMarks": total_marks,
            "totalQuestions": total_questions, "instructions": instructions, "sections": sections,
            "answerKey": answer_key, "solutions": solutions,
        }

    flat = {c: [q for s in sets[c]["sections"] for q in s["questions"]] for c in SET_CODES}
    by_orig = {c: {q["originalId"]: q for q in flat[c]} for c in SET_CODES}
    matrix = []
    for qp_row in flat["P"]:
        keys = {}
        for c in SET_CODES:
            q = by_orig[c].get(qp_row["originalId"], qp_row)
            keys[c] = {"qNumber": q["qNumber"], "correct": q["correctOption"]}
        matrix.append({"baseNumber": qp_row["qNumber"], "subject": qp_row["subject"], "chapter": qp_row["chapter"], "setKeys": keys})

    return {
        "examId": exam_id,
        "title": bp.get("title"),
        "pattern": bp.get("pattern"),
        "institutionName": institution,
        "academicYear": academic_year,
        "durationMinutes": bp.get("durationMinutes"),
        "totalMarks": total_marks,
        "totalQuestions": total_questions,
        "instructions": instructions,
        "createdAt": datetime.now(dt_timezone.utc).isoformat().replace("+00:00", "Z"),
        "sets": sets,
        "masterAnswerKeyMatrix": matrix,
    }
