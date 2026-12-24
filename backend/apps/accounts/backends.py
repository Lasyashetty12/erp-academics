from django.contrib.auth.backends import ModelBackend

from apps.accounts.models import Role, User

from apps.accounts.models import Role, User


def _one(qs, field: str, typed: str):
    """The single profile whose `field` matches what was typed, ignoring case; the exact spelling breaks a tie."""
    matches = list(qs.filter(**{f"{field}__iexact": typed})[:2])
    if len(matches) > 1:
        matches = [m for m in matches if getattr(m, field) == typed]
    return matches[0] if len(matches) == 1 else None


class RegisterNumberBackend(ModelBackend):
    """Lets students sign in with their register / roll number and faculty with their employee ID.

    Those are what the Add student and Add faculty forms ask for, but the stored usernames differ
    (student_<register>, or the email name). Runs after ModelBackend, so a real username always wins.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or password is None:
            return None
        from apps.academics.models import StaffType, StudentProfile, TeacherProfile

        typed = str(username).strip()
        from apps.academics.parents import login_number

        # A parent types their mobile number the way they write it: "98450 12345", "+91 98450 12345".
        number = login_number(typed)
        if number and number != typed:
            parent = User.objects.filter(username=number, role=Role.PARENT).first()
            if parent and parent.check_password(password) and self.user_can_authenticate(parent):
                return parent
        profile = _one(StudentProfile.objects.select_related("user"), "register_number", typed) or _one(
            TeacherProfile.objects.select_related("user").filter(staff_type=StaffType.TEACHING), "employee_code", typed
        )
        if profile is None:
            return None
        user = profile.user
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
