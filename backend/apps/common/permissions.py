from rest_framework.permissions import BasePermission


def roles(*allowed):
    """Build a permission class that admits only the given user roles.

    The frontend hides screens by role, but that does not protect data, so every
    view that returns or changes records checks the role on the server.
    """

    class RolePermission(BasePermission):
        message = "Your role cannot perform this action."

        def has_permission(self, request, view):
            user = request.user
            return bool(user and user.is_authenticated and user.role in allowed)

    RolePermission.__name__ = "Roles_" + "_".join(allowed)
    return RolePermission


class QuestionPaperStaff(BasePermission):
    """The question paper generator is for staff: admins, principals, HODs and teachers."""

    message = "The question paper generator is for staff."
    allowed = ("ADMIN", "PRINCIPAL", "HOD", "TEACHER", "EXAM_DEPARTMENT")

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role in self.allowed)
