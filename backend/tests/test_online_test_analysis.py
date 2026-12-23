"""A student's test keeps the time spent on each question, and the analysis shows it with chapter and concept."""

from datetime import date, timedelta

import pytest
from rest_framework.test import APIClient

from apps.academics.models import Subject
from apps.accounts.models import Role
from apps.online_tests.models import OnlineTest

from .conftest import PASSWORD, make_user


def login(username):
    c = APIClient()
    assert c.post("/api/auth/login", {"username": username, "password": PASSWORD}, format="json").status_code == 200
    return c


@pytest.fixture
def teacher(db):
    return make_user("tch", Role.ADMIN)


def _test_with_questions(teacher, school_class):
    phy = Subject.objects.create(school_class=school_class, name="Physics", code="PHY")
    t = OnlineTest.objects.create(title="Grand Test", mode="ONLINE", school_class=school_class, subject=phy,
                                  scheduled_date=date.today() - timedelta(days=1), total_marks=8)
    c = login("tch")
    ids = []
    for i, key in enumerate("AB"):
        body = {
            "question_text": f"Q{i} $x^2$ [[img:0]]", "option_a": "1", "option_b": "2", "option_c": "3", "option_d": "4",
            "correct_option": key, "marks": 4, "images": ["/media/a.png"], "subject_name": "Physics",
            "chapter": "Current Electricity", "concept": "Ohm's law", "solution": "Because.",
        }
        ids.append(c.post(f"/api/online-tests/{t.id}/questions/", body, format="json").json()["id"])
    return t, ids


def test_questions_keep_pictures_chapter_and_concept(teacher, school_class, students):
    t, _ = _test_with_questions(teacher, school_class)
    q = login("stu1").get(f"/api/online-tests/{t.id}/").json()["questions"][0]
    assert q["images"] == ["/media/a.png"] and q["chapter"] == "Current Electricity" and q["concept"] == "Ohm's law"
    assert "correct_option" not in q and "solution" not in q  # a student must not see the answer while attending


def test_submit_stores_time_and_analysis_shows_it(teacher, school_class, students):
    t, ids = _test_with_questions(teacher, school_class)
    c = login("stu1")
    r = c.post(f"/api/online-tests/{t.id}/submit/", {
        "answers": {str(ids[0]): "A", str(ids[1]): "C"},
        "stats": {str(ids[0]): {"secs": 30, "visited": True, "marked": False}, str(ids[1]): {"secs": 12, "visited": True, "marked": True}, "999": {"secs": 5}},
    }, format="json")
    assert r.status_code == 200 and r.json()["marks_obtained"] == 4
    d = c.get(f"/api/online-tests/{t.id}/my-analysis/").json()
    assert d["time_used_secs"] == 42 and d["class_size"] == 1
    first, second = d["questions"]
    assert (first["status"], first["secs"], first["chapter"], first["concept"], first["batch_right_pct"]) == ("correct", 30, "Current Electricity", "Ohm's law", 100.0)
    assert (second["status"], second["flagged"], second["key"], second["solution"]) == ("wrong", True, "B", "Because.")


def test_analysis_needs_a_submission_and_is_private(teacher, school_class, students):
    t, ids = _test_with_questions(teacher, school_class)
    assert login("stu1").get(f"/api/online-tests/{t.id}/my-analysis/").status_code == 404
    login("stu1").post(f"/api/online-tests/{t.id}/submit/", {"answers": {}}, format="json")
    assert login("stu2").get(f"/api/online-tests/{t.id}/my-analysis/").status_code == 404  # stu2 never submitted


def test_a_test_is_worth_its_questions_and_the_profile_analysis_groups_by_subject_and_chapter(teacher, school_class, students):
    t, ids = _test_with_questions(teacher, school_class)
    t.refresh_from_db()
    assert t.total_marks == 8  # two questions of 4 marks, not the default 100
    c = login("stu1")
    c.post(f"/api/online-tests/{t.id}/submit/", {"answers": {str(ids[0]): "A"}, "stats": {str(ids[0]): {"secs": 30, "visited": True}}}, format="json")
    tests = c.get(f"/api/online-tests/student/{students[0].id}/analysis/").json()["tests"]
    assert len(tests) == 1 and tests[0]["max"] == 8 and tests[0]["marks"] == 4
    sub = tests[0]["subjects"][0]
    assert sub["subject"] == "Physics" and sub["max"] == 8
    q = sub["questions"][0]
    assert (q["chapter"], q["concept"], q["secs"], q["status"]) == ("Current Electricity", "Ohm's law", 30, "correct")


def test_a_test_you_just_submitted_shows_in_your_profile_analysis_before_its_window_closes(teacher, school_class, students):
    t, ids = _test_with_questions(teacher, school_class)
    OnlineTest.objects.filter(id=t.id).update(scheduled_date=date.today(), start_time="00:00", duration_minutes=24 * 60)  # still open all day
    c = login("stu1")
    c.post(f"/api/online-tests/{t.id}/submit/", {"answers": {str(ids[0]): "A"}}, format="json")
    assert [x["id"] for x in c.get(f"/api/online-tests/student/{students[0].id}/analysis/").json()["tests"]] == [str(t.id)]
    assert login("stu2").get(f"/api/online-tests/student/{students[1].id}/analysis/").json()["tests"] == []  # not written by this student


def test_a_tests_status_follows_the_clock_and_cannot_be_set_by_hand(teacher, school_class, students):
    from django.utils import timezone

    now = timezone.localtime()
    t = OnlineTest.objects.create(title="Timed", mode="ONLINE", school_class=school_class, scheduled_date=now.date(), start_time=(now - timedelta(minutes=5)).time(), duration_minutes=60, total_marks=4)
    c = login("tch")
    status = lambda: c.get(f"/api/online-tests/{t.id}/").json()["test"]["status"]  # noqa: E731
    assert status() == "LIVE"
    assert c.put(f"/api/online-tests/{t.id}/", {"status": "CANCELLED"}, format="json").status_code == 200
    assert status() == "LIVE"  # the request cannot change it
    OnlineTest.objects.filter(id=t.id).update(duration_minutes=1)  # the window has now closed
    assert status() == "COMPLETED"
    OnlineTest.objects.filter(id=t.id).update(start_time=(now + timedelta(minutes=30)).time(), duration_minutes=60)
    assert status() == "SCHEDULED"


def test_a_closed_test_cannot_be_opened_by_a_student_who_never_wrote_it(teacher, school_class, students):
    t, ids = _test_with_questions(teacher, school_class)
    OnlineTest.objects.filter(id=t.id).update(start_time="00:00", duration_minutes=30)  # closed long ago (the test is dated yesterday)
    assert login("stu1").get(f"/api/online-tests/{t.id}/").status_code == 403
    assert login("tch").get(f"/api/online-tests/{t.id}/").status_code == 200  # staff still see it


def test_a_test_that_has_not_opened_gives_the_student_its_details_but_no_questions(teacher, school_class, students):
    from django.utils import timezone

    t, _ = _test_with_questions(teacher, school_class)
    soon = timezone.localtime() + timedelta(hours=2)
    OnlineTest.objects.filter(id=t.id).update(scheduled_date=soon.date(), start_time=soon.time(), duration_minutes=30)
    res = login("stu1").get(f"/api/online-tests/{t.id}/")
    assert res.status_code == 200
    d = res.json()
    assert d["locked"] is True and d["questions"] == [] and d["test"]["opens_at"] and d["test"]["question_count"] == 2 and d["server_time"]
