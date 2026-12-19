"""Reports are made by themselves once a test has been conducted, and marks can be entered for offline tests."""

from datetime import date, timedelta

import pytest
from rest_framework.test import APIClient

from apps.academics.models import Subject
from apps.accounts.models import Role
from apps.online_tests.models import OnlineTest, OnlineTestSubmission

from .conftest import PASSWORD, make_user


def login(username):
    c = APIClient()
    assert c.post("/api/auth/login", {"username": username, "password": PASSWORD}, format="json").status_code == 200
    return c


def make_test(school_class, title="Grand Test 3", subject=None, when=None, **kw):
    return OnlineTest.objects.create(
        title=title, mode=kw.pop("mode", "OFFLINE"), school_class=school_class, subject=subject,
        scheduled_date=when or date.today() - timedelta(days=1), total_marks=kw.pop("total_marks", 100), **kw,
    )


@pytest.fixture
def admin(db):
    return make_user("boss", Role.ADMIN)


def test_a_conducted_test_gets_a_report_named_after_it(admin, school_class, students):
    make_test(school_class)
    r = login("boss").get("/api/online-tests/reports/").json()["reports"]
    assert len(r) == 1 and r[0]["name"] == "Grand Test 3"
    assert len(r[0]["students"]) == 3  # the class, not the other class
    assert r[0]["appeared"] == 0


def test_a_test_that_has_not_happened_yet_has_no_report(admin, school_class, students):
    make_test(school_class, when=date.today() + timedelta(days=3))
    assert login("boss").get("/api/online-tests/reports/").json()["reports"] == []


def test_cancelled_tests_have_no_report(admin, school_class, students):
    make_test(school_class, status="CANCELLED")
    assert login("boss").get("/api/online-tests/reports/").json()["reports"] == []


def test_tests_with_one_name_and_date_share_a_report_with_a_column_each(admin, school_class, students):
    phy = Subject.objects.create(school_class=school_class, name="Physics", code="PHY")
    chem = Subject.objects.create(school_class=school_class, name="Chemistry", code="CHE")
    a = make_test(school_class, subject=phy, total_marks=180)
    b = make_test(school_class, title="grand test 3", subject=chem, total_marks=180)
    c = login("boss")
    for test, marks in ((a, [150, 100, 120]), (b, [90, 170, 130])):
        c.put(f"/api/online-tests/{test.id}/marks/", {"marks": {str(s.id): m for s, m in zip(students[:3], marks)}}, format="json")
    rep = c.get("/api/online-tests/reports/").json()["reports"]
    assert len(rep) == 1
    r = rep[0]
    assert [t["subject"] for t in r["tests"]] == ["Chemistry", "Physics"] and r["full_marks"] == 360
    by_name = {s["name"]: s for s in r["students"]}
    assert by_name["Student2"]["total"] == 270 and by_name["Student2"]["rank"] == 1
    assert [s["rank"] for s in r["students"]] == [1, 2, 3]
    assert r["highest"] == 270 and r["average"] == 253.3 and r["appeared"] == 3


def test_marks_entry_validates_and_completes_an_offline_test(admin, school_class, students):
    t = make_test(school_class)
    c = login("boss")
    url = f"/api/online-tests/{t.id}/marks/"
    assert c.put(url, {"marks": {str(students[3].id): 50}}, format="json").status_code == 400  # other class
    assert c.put(url, {"marks": {str(students[0].id): 101}}, format="json").status_code == 400  # over the total
    assert c.put(url, {"marks": {str(students[0].id): "abc"}}, format="json").status_code == 400
    assert c.put(url, {"marks": {str(students[0].id): 77.5}}, format="json").status_code == 200
    t.refresh_from_db()
    assert t.status == "COMPLETED"
    assert OnlineTestSubmission.objects.get(test=t, student=students[0]).marks_obtained == 77.5
    assert c.put(url, {"marks": {str(students[0].id): None}}, format="json").status_code == 200
    assert OnlineTestSubmission.objects.get(test=t, student=students[0]).marks_obtained is None


def test_students_and_parents_cannot_open_reports_or_enter_marks(db, school_class, students):
    t = make_test(school_class)
    for role in (Role.STUDENT, Role.PARENT):
        make_user(f"x_{role}", role)
        c = login(f"x_{role}")
        assert c.get("/api/online-tests/reports/").status_code == 403
        assert c.put(f"/api/online-tests/{t.id}/marks/", {"marks": {}}, format="json").status_code == 403
