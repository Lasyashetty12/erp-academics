"""Tests made by Exam Management. When an exam is saved, every class gets an online test for the paper it writes, so the
exam shows in the student's Tests the moment it is created. The questions come from the saved question paper."""

from __future__ import annotations

from django.db.models import Sum

from apps.academics.models import SchoolClass
from apps.online_tests.models import OnlineTest, OnlineTestQuestion


def _letter(value) -> str:
    v = str(value or "").strip().upper()
    return v if v in ("A", "B", "C", "D") else ""


def _paper_questions(paper):
    """The paper's single-answer A-D questions, in paper order, as OnlineTestQuestion field dicts."""
    from qpaper import services

    snaps = services.paper_questions(paper)
    out = []
    for sub in paper.structure.get("subjects", []):
        for sec in sub.get("sections", []):
            if sec.get("type") != "single":
                continue
            marks = (sec.get("marking") or {}).get("full") or 1
            for key in paper.slots.get(sec["id"], []):
                q = snaps.get(key) if key else None
                opts = (q or {}).get("options") or []
                if not q or q.get("kind") != "single" or len(opts) != 4 or not _letter(q.get("answer")) or not str(q.get("text") or "").strip():
                    continue
                out.append({
                    "question_text": q["text"],
                    "option_a": (opts[0].get("text") or "").strip() or ("[[img:0]]" if opts[0].get("images") else ""),
                    "option_b": (opts[1].get("text") or "").strip() or ("[[img:0]]" if opts[1].get("images") else ""),
                    "option_c": (opts[2].get("text") or "").strip() or ("[[img:0]]" if opts[2].get("images") else ""),
                    "option_d": (opts[3].get("text") or "").strip() or ("[[img:0]]" if opts[3].get("images") else ""),
                    "correct_option": _letter(q["answer"]), "marks": marks,
                    "images": q.get("images") or [], "option_images": [o.get("images") or [] for o in opts],
                    "subject_name": sub.get("name", ""), "chapter": q.get("chapter") or "", "concept": q.get("topic") or "",
                    "solution": q.get("solution") or "", "solution_images": q.get("solutionImages") or [],
                })
    return out


def sync_exam_tests(plan, user=None) -> None:
    """Make the plan's tests match the plan: one per paper and class. Tests students have already started are never
    changed or removed."""
    from qpaper.models import Paper

    wanted: set[tuple[str, int]] = set()
    multiple = len(plan.papers or []) > 1
    for p in plan.papers or []:
        paper = Paper.objects.filter(pk=p["id"]).first()
        if paper is None:
            continue
        questions = None  # read once per paper, only if some class needs it
        for cid in p.get("sectionIds") or []:
            cls = SchoolClass.objects.filter(pk=cid).first()
            if cls is None:
                continue
            wanted.add((p["id"], cls.id))
            title = f"{plan.name} · {paper.name}" if multiple else plan.name
            test = OnlineTest.objects.filter(exam_plan=plan, paper_id=p["id"], school_class=cls).first()
            if test is not None and test.submissions.exists():
                continue
            fields = {
                "title": title[:255], "mode": OnlineTest.Mode.ONLINE, "scheduled_date": plan.date, "start_time": plan.start_time,
                "duration_minutes": p.get("durationMin") or plan.duration_min,
            }
            if test is None:
                test = OnlineTest.objects.create(exam_plan=plan, paper_id=p["id"], school_class=cls, created_by=user, **fields)
            else:
                for k, v in fields.items():
                    setattr(test, k, v)
                test.save()
            if not test.questions.exists():
                if questions is None:
                    questions = _paper_questions(paper)
                OnlineTestQuestion.objects.bulk_create([OnlineTestQuestion(test=test, sort_order=i, **q) for i, q in enumerate(questions)])
            total = test.questions.aggregate(t=Sum("marks"))["t"]
            if total and total != test.total_marks:
                OnlineTest.objects.filter(pk=test.pk).update(total_marks=total)
    # a paper or class taken out of the exam: its test goes too, unless students already wrote it
    for t in OnlineTest.objects.filter(exam_plan=plan):
        if (t.paper_id, t.school_class_id) not in wanted and not t.submissions.exists():
            t.delete()


def remove_exam_tests(plan) -> None:
    """The exam is removed: tests nobody has written go with it; written ones stay (they lose the link)."""
    for t in OnlineTest.objects.filter(exam_plan=plan):
        if not t.submissions.exists():
            t.delete()
