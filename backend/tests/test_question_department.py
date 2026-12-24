from apps.academics.models import TeacherProfile
from qpaper.access import can_edit_question
from tests.conftest import make_user
from apps.accounts.models import Role


def _teacher(name, department):
    return TeacherProfile.objects.create(user=make_user(name, Role.TEACHER), employee_code=name.upper(), department=department)


def test_only_the_owning_department_changes_a_question(db):
    chem = _teacher("chem1", "Chemistry Department")
    phys = _teacher("phys1", "Physics Department")
    maths = _teacher("math1", "Mathematics Department")
    assert can_edit_question(chem.user, "Chemistry")
    assert not can_edit_question(phys.user, "Chemistry")
    assert can_edit_question(maths.user, "Maths")  # short names still match
    assert not can_edit_question(maths.user, "Physics")


def test_admin_principal_and_exam_office_change_any_subject(db):
    for i, role in enumerate((Role.ADMIN, Role.PRINCIPAL, Role.EXAM_DEPARTMENT)):
        assert can_edit_question(make_user(f"u{i}", role), "Chemistry")


def test_a_teacher_without_a_department_changes_nothing(db):
    t = _teacher("nodept", "")
    assert not can_edit_question(t.user, "Chemistry")
