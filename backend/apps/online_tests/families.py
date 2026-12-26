"""Which entrance exam a test belongs to (NEET, JEE, KCET), decided by the question paper it was made from.

A paper made as NEET, JEE Main or JEE Advanced in the Question Paper Generator carries that in its structure. A paper
that says KCET in its exam label or name is KCET. A test with no paper falls back to the words in its title."""

from __future__ import annotations

FAMILIES = ("NEET", "JEE", "KCET")


def paper_family(paper) -> str:
    exam = str((paper.structure or {}).get("exam", "")).lower()
    if exam == "neet":
        return "NEET"
    if exam.startswith("jee"):
        return "JEE"
    text = f"{paper.exam_label} {paper.name}".upper()
    for fam in FAMILIES:
        if fam in text:
            return fam
    return ""


def paper_families(paper_ids) -> dict[str, str]:
    """{paper id: family} for the papers that have one."""
    from qpaper.models import Paper

    ids = [p for p in set(paper_ids) if p]
    out = {}
    if ids:
        for p in Paper.objects.filter(pk__in=ids):
            fam = paper_family(p)
            if fam:
                out[str(p.id)] = fam
    return out


def title_family(title: str) -> str:
    t = (title or "").upper()
    return next((f for f in FAMILIES if f in t), "")


def test_family(test, by_paper: dict[str, str]) -> str:
    return by_paper.get(test.paper_id or "") or title_family(test.title)
