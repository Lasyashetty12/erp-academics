"""Role-based access control permissions matching existing ERP roles."""
from rest_framework.permissions import BasePermission


ALL_ROLES = (
    "ADMIN",
    "PRINCIPAL",
    "HOD",
    "TEACHER",
    "FLOOR_ATTENDER",
    "NON_TEACHING_STAFF",
    "GATE_STAFF",
    "WARDEN",
    "HEAD_WARDEN",
    "STUDENT",
    "PARENT",
    "EXAM_DEPARTMENT",
)


def make_role_permission(*roles: str) -> type[BasePermission]:
    """Build a DRF permission class restricting access to specified ERP roles."""
    allowed = frozenset(roles)

    class _RolePermission(BasePermission):
        def has_permission(self, request, view) -> bool:
            user = getattr(request, "user", None)
            if not user or not user.is_authenticated:
                return False
            return getattr(user, "role", None) in allowed

    _RolePermission.__name__ = f"RolePermission_{'_'.join(sorted(allowed))}"
    return _RolePermission


IsAdminOrPrincipal = make_role_permission("ADMIN", "PRINCIPAL")
IsManagement = make_role_permission("ADMIN", "PRINCIPAL", "HOD")
IsTeachingStaff = make_role_permission("ADMIN", "PRINCIPAL", "HOD", "TEACHER")
IsExamStaff = make_role_permission("ADMIN", "PRINCIPAL", "HOD", "TEACHER", "EXAM_DEPARTMENT")
IsHostelStaff = make_role_permission("ADMIN", "PRINCIPAL", "WARDEN", "HEAD_WARDEN")
IsGateStaff = make_role_permission("ADMIN", "PRINCIPAL", "GATE_STAFF", "WARDEN", "HEAD_WARDEN")


def branch_for(user, requested) -> str | None:
    """The branch a request may work on: only an admin can pick one other than their own."""
    return requested if requested and user.role == "ADMIN" else user.branch_id
