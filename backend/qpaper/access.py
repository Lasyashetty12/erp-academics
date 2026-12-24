"""Who may change a college question: admins, the principal and the exam department, and teachers of the department
that owns the question's subject ("Chemistry Department" owns Chemistry questions)."""

from __future__ import annotations

ANY_SUBJECT = ("ADMIN", "PRINCIPAL", "EXAM_DEPARTMENT")


def _norm(name: str) -> str:
    n = (name or "").strip().lower()
    return n[: -len(" department")] if n.endswith(" department") else n


def can_edit_question(user, subject: str) -> bool:
    if not (user and user.is_authenticated):
        return False
    if user.is_superuser or user.role in ANY_SUBJECT:
        return True
    from apps.academics.models import TeacherProfile

    profile = TeacherProfile.objects.filter(user=user).first()
    dept, subj = _norm(profile.department if profile else ""), _norm(subject)
    if not dept or not subj:
        return False
    # "Maths" / "Mathematics" style short names still match
    return dept == subj or (len(dept) >= 4 and len(subj) >= 4 and dept[:4] == subj[:4])
