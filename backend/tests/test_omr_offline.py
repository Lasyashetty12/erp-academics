"""Offline tests: scanned OMR sheets are graded against the paper's questions and show up in the usual analysis."""

from datetime import date

from django.core.files.uploadedfile import SimpleUploadedFile

from apps.accounts.models import Role
from apps.online_tests import omr
from apps.online_tests.models import OmrSheet, OnlineTest, OnlineTestQuestion, OnlineTestSubmission

from .conftest import make_user
from .test_online_test_analysis import login


def _test_with_key(school_class):
    t = OnlineTest.objects.create(title="NEET mock", mode="OFFLINE", school_class=school_class, scheduled_date=date.today(), paper_id="p1")
    for i, ans in enumerate("ABC"):
        OnlineTestQuestion.objects.create(
            test=t, question_text=f"q{i}", option_a="1", option_b="2", option_c="3", option_d="4", correct_option=ans,
            marks=4, sort_order=i, subject_name="Physics" if i < 2 else "Chemistry", concept=f"c{i}",
        )
    return t


def test_questions_can_be_added_to_an_offline_test_with_a_paper(db, school_class):
    make_user("tch", Role.ADMIN)
    c = login("tch")
    t = OnlineTest.objects.create(title="x", mode="OFFLINE", school_class=school_class, scheduled_date=date.today(), paper_id="p1")
    r = c.post(f"/api/online-tests/{t.id}/questions/", {
        "question_text": "q", "option_a": "1", "option_b": "2", "option_c": "3", "option_d": "4", "correct_option": "A",
    }, format="json")
    assert r.status_code == 201, r.content


def test_sheet_is_read_matched_and_graded(db, school_class, students, monkeypatch):
    make_user("tch", Role.ADMIN)
    c = login("tch")
    t = _test_with_key(school_class)
    stu = students[0]
    stu.register_number = "20250017"
    stu.save()
    monkeypatch.setattr(omr, "queue_scan", lambda sid: omr._scan(sid))
    monkeypatch.setattr(omr, "_run_engine", lambda path, exam: {
        "success": True, "roll_number": "20250017", "series": "Q", "answers": {"1": "A", "2": "C", "3": "BLANK"},
    })
    f = SimpleUploadedFile("s.png", b"\x89PNG fake", content_type="image/png")
    r = c.post(f"/api/online-tests/{t.id}/omr/", {"files": [f], "exam": "neet"}, format="multipart")
    assert r.status_code == 201, r.content
    sheet = OmrSheet.objects.get()
    assert sheet.status == "READ" and sheet.student_id == stu.id and sheet.graded
    sub = OnlineTestSubmission.objects.get(test=t, student=stu)
    assert sub.marks_obtained == 4  # only question 1 is right
    # the usual analysis reads it: correct / wrong / skipped with subject and concept
    a = c.get(f"/api/online-tests/{t.id}/my-analysis/?student_id={stu.id}").json()
    assert [q["status"] for q in a["questions"]] == ["correct", "wrong", "skipped"]
    assert a["questions"][0]["subject"] == "Physics" and a["questions"][2]["concept"] == "c2"
    row = c.get(f"/api/online-tests/{t.id}/omr/").json()["sheets"][0]
    assert row["student_name"] and row["marked"] == 2


def test_unmatched_sheet_waits_for_a_student(db, school_class, students, monkeypatch):
    make_user("tch", Role.ADMIN)
    c = login("tch")
    t = _test_with_key(school_class)
    monkeypatch.setattr(omr, "queue_scan", lambda sid: omr._scan(sid))
    monkeypatch.setattr(omr, "_run_engine", lambda path, exam: {"success": True, "roll_number": "99999999", "series": "P", "answers": {"1": "A", "2": "B", "3": "C"}})
    c.post(f"/api/online-tests/{t.id}/omr/", {"files": [SimpleUploadedFile("s.png", b"x", content_type="image/png")]}, format="multipart")
    sheet = OmrSheet.objects.get()
    assert sheet.student_id is None and not sheet.graded
    r = c.patch(f"/api/online-tests/{t.id}/omr/{sheet.id}/", {"student_id": students[1].id}, format="json")
    assert r.status_code == 200
    assert OnlineTestSubmission.objects.get(test=t, student=students[1]).marks_obtained == 12  # all three match the key


def test_a_scan_that_never_reported_back_is_marked_failed(db, school_class):
    from datetime import timedelta

    from django.utils import timezone

    make_user("tch", Role.ADMIN)
    c = login("tch")
    t = _test_with_key(school_class)
    sheet = OmrSheet.objects.create(test=t, image="omr/x.png", status="SCANNING")
    OmrSheet.objects.filter(id=sheet.id).update(created_at=timezone.now() - timedelta(minutes=30))
    row = c.get(f"/api/online-tests/{t.id}/omr/").json()["sheets"][0]
    assert row["status"] == "FAILED" and "stopped" in row["error"]


def test_offline_unanswered_counts_as_skipped_not_never_opened(db, school_class, students):
    from django.utils import timezone

    make_user("tch", Role.ADMIN)
    c = login("tch")
    t = _test_with_key(school_class)
    q = list(t.questions.all())
    OnlineTestSubmission.objects.create(test=t, student=students[0], marks_obtained=4, answers={str(q[0].id): "A"}, submitted_at=timezone.now())
    a = c.get(f"/api/online-tests/{t.id}/my-analysis/?student_id={students[0].id}").json()
    assert all(x["visited"] for x in a["questions"])
    row = [r for r in c.get("/api/online-tests/").json()["tests"] if r["id"] == t.id][0]
    assert row["question_count"] == 3
