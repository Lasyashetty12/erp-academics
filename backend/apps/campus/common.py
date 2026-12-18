"""Role groups and small helpers shared by the campus views."""

from rest_framework import status
from rest_framework.response import Response

from apps.accounts.models import Role
from apps.common.permissions import roles

OFFICE = (Role.ADMIN, Role.PRINCIPAL)
HOSTEL_STAFF = (Role.WARDEN, Role.HEAD_WARDEN)
STAFF_ROLES = (
    Role.ADMIN, Role.PRINCIPAL, Role.HOD, Role.TEACHER, Role.STAFF, Role.EXAM_DEPARTMENT,
    Role.WARDEN, Role.HEAD_WARDEN, Role.FLOOR_ATTENDER, Role.GATE_STAFF,
)
EVERYONE = STAFF_ROLES + (Role.STUDENT, Role.PARENT)

IsStaff = roles(*STAFF_ROLES)
IsSignedIn = roles(*EVERYONE)
IsOffice = roles(*OFFICE)


def error(message, code=status.HTTP_400_BAD_REQUEST):
    """Same error shape as the people screens: {"error": "..."}."""
    return Response({"error": message}, status=code)


def whole(value, label, low, high):
    """An int within [low, high], or a ValueError whose text is shown to the user."""
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a whole number.")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a whole number.") from None
    if not low <= number <= high:
        raise ValueError(f"{label} must be between {low} and {high}.")
    return number


def text(data, key, limit):
    return str((data or {}).get(key) or "").strip()[:limit]
