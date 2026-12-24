"""A parent signs in with their mobile number (password 123456 until changed) and is linked to their children."""

from apps.accounts.models import Role, User

DEFAULT_PARENT_PASSWORD = "123456"


def login_number(raw) -> str:
    """The digits of the parent's number, used as the login id ("+91 98450 12345" -> "9845012345").

    Not checked beyond having some digits: whatever number is on the student's record is the login.
    """
    digits = "".join(ch for ch in str(raw or "") if ch.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits[:30]


def ensure_parent_account(sp, password=DEFAULT_PARENT_PASSWORD):
    """Link the student to the parent account named by their number, making the account if it is new.

    Brothers and sisters who share a number share one parent account. Returns the user, or None if the
    student's parent phone is not a usable mobile number.
    """
    number = login_number(sp.parent_phone)
    if not number:
        return None
    user = User.objects.filter(username=number).first()
    if user is None:
        first, _, last = (sp.parent_name or "Parent").strip().partition(" ")
        user = User.objects.create_user(
            username=number, password=password, role=Role.PARENT, first_name=first, last_name=last, phone=number
        )
    elif user.role != Role.PARENT:
        return None
    if sp.parent_user_id != user.id:
        sp.parent_user = user
        sp.save(update_fields=["parent_user", "updated_at"])
    return user
