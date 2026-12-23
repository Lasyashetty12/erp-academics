from django.contrib.auth.backends import ModelBackend


class RegisterNumberBackend(ModelBackend):
    """Lets a student sign in with the register / roll number typed on the Add student form.

    Their stored username is student_<register>, so the plain username check misses it.
    Runs after ModelBackend, so a real username always wins.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or password is None:
            return None
        from apps.academics.models import StudentProfile

        register = str(username).strip()
        matches = list(StudentProfile.objects.select_related("user").filter(register_number__iexact=register)[:2])
        if len(matches) > 1:  # differ only by case: insist on the exact spelling
            matches = [m for m in matches if m.register_number == register]
        if len(matches) != 1:
            return None
        user = matches[0].user
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
