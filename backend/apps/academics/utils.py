"""Shared academic helpers (HOD scope, day-of-week resolution, DB today date)."""
from __future__ import annotations

from datetime import date, datetime

from django.utils import timezone

from apps.accounts.models import User
from apps.core.models import Department

DAY_ORDER = {
    "Monday": 1,
    "Tuesday": 2,
    "Wednesday": 3,
    "Thursday": 4,
    "Friday": 5,
    "Saturday": 6,
    "Sunday": 7,
}


def resolve_hod_department_id(user: User) -> str | None:
    """Return the department owned by an HOD user, or None for non-HOD roles."""
    if getattr(user, "role", None) != "HOD":
        return None
    dept = Department.objects.filter(hod_user_id=user.id).values_list("id", flat=True).first()
    return dept


def today_iso() -> str:
    """Return current local date in configured Asia/Kolkata timezone as YYYY-MM-DD."""
    return timezone.localdate().isoformat()


def day_of_week_for_date(date_str: str | None = None) -> str:
    """Map YYYY-MM-DD date string to weekday name matching legacy Sunday->Monday fallback."""
    if not date_str:
        dt = timezone.localdate()
    else:
        try:
            dt = date.fromisoformat(str(date_str)[:10])
        except ValueError:
            dt = datetime.fromisoformat(str(date_str).replace("Z", "+00:00")).date()
    name = dt.strftime("%A")
    return "Monday" if name == "Sunday" else name
