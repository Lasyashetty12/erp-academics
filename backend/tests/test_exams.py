"""Tests, board marks, reports, and the full PU exam-management workflow."""
from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from apps.core.models import Notification
from apps.exams.models import ExamInvigilatorAssignment, ExamSession, ExamStudentAllocation, PuExam
from apps.exams.utils import batch_color, competition_rank


def test_batch_color_matches_typescript_hash():
    # Expected values computed with the client/server batchColor.ts algorithm in Node.
    assert batch_color("cls-2pu", "sec-a") == "#16a34a"
    assert batch_color("cls-2pu", "sec-b") == "#d97706"
    assert batch_color(
        "class-1f9e3c2a-77aa-4d1b-9c0e-2b8f3f6a1d55", "section-0c1b2a39-5e6f-4a7b-8c9d-0e1f2a3b4c5d"
    ) == "#7c3aed"


def test_competition_rank_ties():
    assert competition_rank([90, 80, 90, 70]) == [1, 3, 1, 4]


def test_online_test_flow_hides_answers_from_students(campus, api):
    teacher = api(campus.teachers[0].user)
    res = teacher.post("/api/tests", {
        "title": "Unit 1", "mode": "ONLINE", "class_id": campus.klass.id, "batch_id": campus.batch.id,
        "subject_id": campus.subject.id, "scheduled_date": "2026-12-10", "total_marks": 2,
    }, format="json")
    assert res.status_code == 201
    test_id = res.data["id"]
    q1 = teacher.post(f"/api/tests/{test_id}/questions", {
        "question_text": "1+1", "option_a": "1", "option_b": "2", "option_c": "3", "option_d": "4", "correct_option": "B",
    }, format="json").data["id"]
    teacher.post(f"/api/tests/{test_id}/questions", {
        "question_text": "2+2", "option_a": "4", "option_b": "2", "option_c": "3", "option_d": "1", "correct_option": "A",
    }, format="json")

    student_user = campus.students[0].user
    student = api(student_user)
    detail = student.get(f"/api/tests/{test_id}").data
    assert all("correct_option" not in q for q in detail["questions"])

    sub = student.post(f"/api/tests/{test_id}/submit", {"answers": {q1: "B"}}, format="json")
    assert sub.status_code == 200
    assert sub.data["marksObtained"] == 1
    # A student cannot submit on behalf of someone else.
    other = student.post(f"/api/tests/{test_id}/submit", {"student_id": campus.students[1].id, "answers": {}}, format="json")
    assert other.status_code == 403
    mine = student.get(f"/api/tests/{test_id}/my-submission").data["submission"]
    assert mine["marks_obtained"] == 1

    listing = teacher.get("/api/tests").data["tests"]
    assert listing[0]["questionCount"] == 2 and listing[0]["submissionCount"] == 1
    assert listing[0]["class_id"] == campus.klass.id


def test_students_cannot_create_tests(campus, api):
    res = api(campus.students[0].user).post("/api/tests", {}, format="json")
    assert res.status_code == 403


def test_board_marks_setup_entry_ranks_and_report_card(campus, api):
    teacher = api(campus.teachers[0].user)
    setup = teacher.post("/api/board-marks/setup", {
        "exam_name": "Cycle 1", "exam_date": "2026-11-01", "subject_id": campus.subject.id,
        "class_id": campus.klass.id, "max_marks": 100, "passing_marks": 35,
    }, format="json")
    assert setup.status_code == 200, setup.content
    es_id, exam_id = setup.data["examSubjectId"], setup.data["examId"]
    # Re-running setup reuses the same exam (case-insensitive name match).
    again = teacher.post("/api/board-marks/setup", {
        "exam_name": "cycle 1", "exam_date": "2026-11-02", "subject_id": campus.subject.id,
        "class_id": campus.klass.id, "max_marks": 100,
    }, format="json")
    assert again.data["examId"] == exam_id

    records = [{"student_id": s.id, "marks_obtained": m} for s, m in zip(campus.students[:3], (80, 95, 80))]
    assert teacher.post(f"/api/board-marks/entry/{es_id}", {"records": records}, format="json").status_code == 200
    sheet = teacher.get(f"/api/board-marks/entry/{es_id}").data["students"]
    ranks = {r["student_id"]: r["marks_obtained"] for r in sheet}
    assert ranks[campus.students[1].id] == 95

    grid = teacher.get(f"/api/board-marks/class/{campus.klass.id}/cycle/{exam_id}").data["grid"]
    assert grid[0]["id"] == campus.students[1].id and grid[0]["classRank"] == 1

    # Report card: own child OK for parent, another student forbidden.
    parent = api(campus.parent)
    ok = parent.post("/api/reports/generate", {"student_id": campus.students[0].id, "exam_id": exam_id}, format="json")
    assert ok.status_code == 200, ok.content
    assert ok.data["summary"]["classRank"] == 2  # tie with 80 behind the 95
    assert ok.data["summary"]["overallPercentage"] == 80
    denied = parent.post("/api/reports/generate", {"student_id": campus.students[1].id, "exam_id": exam_id}, format="json")
    assert denied.status_code == 403

    board = api(campus.admin).get("/api/reports/leaderboard").data["leaderboard"]
    assert board[0]["student_id"] == campus.students[1].id and board[0]["rank"] == 1
    summary = api(campus.admin).get(f"/api/reports/exam/{exam_id}/summary").data
    assert summary["totalStudents"] == 3 and summary["passRate"] == "100%"


def _create_pu_exam(client, campus, exam_date=None, start="09:00", end="12:00"):
    res = client.post("/api/exam-management/exams", {
        "academic_year_id": campus.year.id, "name": "Prelims", "pu_level": "2 PU",
        "batches": [{"class_id": campus.klass.id, "section_id": campus.sec_a.id}, {"class_id": campus.klass.id, "section_id": campus.sec_b.id}],
        "sessions": [{"subject_id": campus.subject.id, "exam_date": exam_date or "2026-12-20", "start_time": start, "end_time": end}],
    }, format="json")
    assert res.status_code == 201, res.content
    exam_id = res.data["id"]
    session_id = ExamSession.objects.get(exam_id=exam_id).id
    return exam_id, session_id


def test_exam_management_full_workflow(campus, api, django_capture_on_commit_callbacks):
    exam_office = api(campus.exam_dept)
    # Rooms: configure small benches so both rooms are needed for 8 students.
    for room in campus.rooms:
        r = exam_office.put(f"/api/exam-management/rooms/{room.id}/config", {"benches": 2, "seats_per_bench": 3}, format="json")
        assert r.status_code == 200, r.content
    rooms = exam_office.get("/api/exam-management/rooms").data["rooms"]
    auto = next(r for r in rooms if r["room_id"] == campus.rooms[0].id)
    assert auto["is_auto_detected"] and auto["assigned_section_id"] == campus.sec_a.id

    exam_id, session_id = _create_pu_exam(exam_office, campus)
    detail = exam_office.get(f"/api/exam-management/exams/{exam_id}").data
    assert detail["totalStudents"] == 8

    alloc = exam_office.post(f"/api/exam-management/sessions/{session_id}/allocate-rooms-auto", {}, format="json")
    assert alloc.status_code == 200, alloc.content
    assert alloc.data["unallocatedStudents"] == 0
    seats = exam_office.post(f"/api/exam-management/sessions/{session_id}/allocate-seats")
    assert seats.status_code == 200 and seats.data["seated"] == 8
    summary = exam_office.get(f"/api/exam-management/sessions/{session_id}/summary").data["summary"]
    assert summary["unallocated"] == 0 and summary["conflicts"] == []

    # Seat swap must not trip the UNIQUE(session, room, seat) constraint.
    a, b = campus.students[0].id, campus.students[6].id
    before = {s.student_id: (s.room_id, s.seat_number) for s in ExamStudentAllocation.objects.filter(exam_session_id=session_id)}
    swap = exam_office.put(f"/api/exam-management/sessions/{session_id}/seats/swap", {"student_id_a": a, "student_id_b": b}, format="json")
    assert swap.status_code == 200, swap.content
    after = {s.student_id: (s.room_id, s.seat_number) for s in ExamStudentAllocation.objects.filter(exam_session_id=session_id)}
    assert after[a] == before[b] and after[b] == before[a]

    # Marking ready fails until every room has an invigilator.
    not_ready = exam_office.post(f"/api/exam-management/exams/{exam_id}/mark-ready")
    assert not_ready.status_code == 400 and "invigilator" in not_ready.data["error"]

    # HOD request → fulfil → auto-assign rooms.
    req = exam_office.post("/api/exam-management/invigilator-requests", {
        "exam_session_id": session_id, "department_id": campus.dept.id, "required_count": 2,
    }, format="json")
    assert req.status_code == 201
    assert Notification.objects.filter(user=campus.hod, title="Invigilator Request").exists()
    hod = api(campus.hod)
    candidates = hod.get(f"/api/exam-management/invigilator-requests/{req.data['id']}/candidates").data["candidates"]
    assert len(candidates) == 3
    fulfil = hod.put(f"/api/exam-management/invigilator-requests/{req.data['id']}/fulfill", {
        "teacher_ids": [campus.teachers[0].id, campus.teachers[1].id],
    }, format="json")
    assert fulfil.status_code == 200
    auto_inv = exam_office.post(f"/api/exam-management/sessions/{session_id}/invigilators/auto")
    assert auto_inv.data["assigned"] == 2 and auto_inv.data["unfilledRoomIds"] == []

    # Invigilator marks attendance only in their own room.
    assignment = ExamInvigilatorAssignment.objects.filter(exam_session_id=session_id).first()
    inv_client = api(assignment.teacher.user)
    own_seat = ExamStudentAllocation.objects.filter(exam_session_id=session_id, room_id=assignment.room_id).first()
    other_seat = ExamStudentAllocation.objects.filter(exam_session_id=session_id).exclude(room_id=assignment.room_id).first()
    ok = inv_client.post(f"/api/exam-management/sessions/{session_id}/attendance", {"allocation_id": own_seat.id, "status": "PRESENT"}, format="json")
    assert ok.status_code == 200
    blocked = inv_client.post(f"/api/exam-management/sessions/{session_id}/attendance", {"allocation_id": other_seat.id, "status": "ABSENT"}, format="json")
    assert blocked.status_code == 403
    visible = inv_client.get(f"/api/exam-management/sessions/{session_id}/seating").data["seating"]
    assert {s["room_id"] for s in visible} == {assignment.room_id}
    assert all(s["batch_color"].startswith("#") for s in visible)

    assert exam_office.post(f"/api/exam-management/exams/{exam_id}/mark-ready").status_code == 200
    with django_capture_on_commit_callbacks(execute=True):
        assert exam_office.post(f"/api/exam-management/exams/{exam_id}/publish").status_code == 200
    assert PuExam.objects.get(id=exam_id).status == "PUBLISHED"
    assert Notification.objects.filter(user=campus.students[0].user, title="Exam Seating Published").exists()
    assert Notification.objects.filter(user=campus.parent, title="Exam Seating Published").exists()

    student_seating = api(campus.students[0].user).get("/api/exam-management/my-seating").data["seating"]
    assert len(student_seating) == 1 and student_seating[0]["subject_name"] == "Physics"
    child = api(campus.parent).get("/api/exam-management/child-seating").data["seating"]
    assert child[0]["student_id"] == campus.students[0].id
    duties = inv_client.get("/api/exam-management/my-duties").data["duties"]
    assert duties[0]["room_id"] == assignment.room_id

    # Students cannot read the raw seating list or published exams can't be deleted.
    assert api(campus.students[0].user).get(f"/api/exam-management/sessions/{session_id}/seating").status_code == 403
    assert exam_office.delete(f"/api/exam-management/exams/{exam_id}").status_code == 400


def test_invigilation_qr_window_and_scan(campus, api):
    exam_office = api(campus.exam_dept)
    now = timezone.localtime()
    start = (now - timedelta(minutes=10)).strftime("%H:%M")
    end = (now + timedelta(minutes=60)).strftime("%H:%M")
    if end < start:  # avoid crossing midnight in the test
        start, end = "00:00", "23:59"
    exam_id, session_id = _create_pu_exam(exam_office, campus, exam_date=now.date().isoformat(), start=start, end=end)
    exam_office.post(f"/api/exam-management/sessions/{session_id}/allocate-rooms-auto", {}, format="json")
    room_id = ExamSession.objects.get(id=session_id).room_allocations.first().room_id
    assignment = ExamInvigilatorAssignment.objects.create(
        id="asg-1", exam_session_id=session_id, room_id=room_id, teacher=campus.teachers[2],
    )
    teacher = api(campus.teachers[2].user)
    token = teacher.post(f"/api/exam-management/duties/{assignment.id}/qr-token")
    assert token.status_code == 200, token.content

    # Other teachers can't mint a token for this duty, and non-exam staff never see the token.
    assert api(campus.teachers[0].user).post(f"/api/exam-management/duties/{assignment.id}/qr-token").status_code == 403
    listed = teacher.get(f"/api/exam-management/sessions/{session_id}/invigilators").data["assignments"]
    assert "qr_token" not in listed[0]

    assert api(campus.teachers[0].user).post("/api/exam-management/invigilation-scan", {"token": token.data["token"]}, format="json").status_code == 403
    scan = api(campus.floor).post("/api/exam-management/invigilation-scan", {"token": token.data["token"]}, format="json")
    assert scan.status_code == 200 and scan.data["alreadyMarked"] is False
    rescan = api(campus.floor).post("/api/exam-management/invigilation-scan", {"token": token.data["token"]}, format="json")
    assert rescan.status_code == 404  # single-use token


def test_exam_management_requires_exam_roles(campus, api):
    assert api(campus.teachers[0].user).get("/api/exam-management/exams").status_code == 403
    assert api(campus.hod).get("/api/exam-management/invigilator-requests").status_code == 200


def test_paper_studio_store_roundtrip(campus, api):
    teacher = api(campus.teachers[0].user)
    assert teacher.put("/api/paper-studio/store/papers/p1", {"title": "Mock"}, format="json").status_code == 200
    assert teacher.get("/api/paper-studio/store/papers/p1").data == {"title": "Mock", "id": "p1"}
    assert teacher.get("/api/paper-studio/store/papers").data == [{"title": "Mock", "id": "p1"}]
    assert teacher.get("/api/paper-studio/store/secrets").status_code == 404
    assert api(campus.students[0].user).get("/api/paper-studio/store/papers").status_code == 403


def test_question_papers_degrade_cleanly_without_pool_db(campus, api):
    teacher = api(campus.teachers[0].user)
    res = teacher.get("/api/question-papers/meta?subject=PHYSICS&klass=11")
    assert res.status_code == 503
    health = teacher.get("/api/question-papers/pools-health").data["pools"]
    assert health["PHY_11"]["status"] == "ERROR"
    omr = teacher.post("/api/question-papers/evaluate-omr", {
        "setCode": "P", "studentAnswers": {"1": "A", "2": "C"}, "masterAnswerKey": {"1": "A", "2": "B"},
        "marksPerQuestion": 4, "negativeMarks": 1,
    }, format="json")
    assert omr.data["result"]["netScore"] == 3


def _online_test(campus, api, **fields):
    """Create an online test with one question (answer B, 1 mark); returns (test_id, question_id)."""
    teacher = api(campus.teachers[0].user)
    payload = {
        "title": "Timed", "mode": "ONLINE", "class_id": campus.klass.id, "batch_id": campus.batch.id,
        "subject_id": campus.subject.id, "scheduled_date": "2026-12-10", "total_marks": 1, **fields,
    }
    res = teacher.post("/api/tests", payload, format="json")
    assert res.status_code == 201, res.content
    q = teacher.post(f"/api/tests/{res.data['id']}/questions", {
        "question_text": "1+1", "option_a": "1", "option_b": "2", "option_c": "3", "option_d": "4", "correct_option": "B",
    }, format="json").data["id"]
    return res.data["id"], q


def test_student_can_submit_only_once_but_teacher_can_correct(campus, api):
    test_id, q = _online_test(campus, api)
    student = api(campus.students[0].user)
    assert student.post(f"/api/tests/{test_id}/submit", {"answers": {q: "A"}}, format="json").status_code == 200
    again = student.post(f"/api/tests/{test_id}/submit", {"answers": {q: "B"}}, format="json")
    assert again.status_code == 409
    assert student.get(f"/api/tests/{test_id}/my-submission").data["submission"]["marks_obtained"] == 0

    teacher = api(campus.teachers[0].user)
    fix = teacher.post(f"/api/tests/{test_id}/submit", {"student_id": campus.students[0].id, "answers": {q: "B"}}, format="json")
    assert fix.status_code == 200 and fix.data["marksObtained"] == 1


def test_only_students_and_teaching_staff_can_submit(campus, api):
    test_id, q = _online_test(campus, api)
    body = {"student_id": campus.students[0].id, "answers": {q: "B"}}
    assert api(campus.parent).post(f"/api/tests/{test_id}/submit", body, format="json").status_code == 403
    assert api(campus.floor).post(f"/api/tests/{test_id}/submit", body, format="json").status_code == 403


def test_online_test_time_window_is_enforced_for_students(campus, api):
    now = timezone.localtime()
    student = api(campus.students[0].user)
    teacher = api(campus.teachers[0].user)

    # Not started yet: questions hidden and answers refused for students; staff still see everything.
    later = now + timedelta(hours=2)
    future_id, q = _online_test(campus, api, scheduled_date=f"{later:%Y-%m-%d}", start_time=f"{later:%H:%M}")
    assert student.get(f"/api/tests/{future_id}").status_code == 403
    assert student.post(f"/api/tests/{future_id}/submit", {"answers": {q: "B"}}, format="json").status_code == 403
    staff_view = teacher.get(f"/api/tests/{future_id}")
    assert staff_view.status_code == 200 and staff_view.data["questions"][0]["correct_option"] == "B"

    # Running now (started 10 minutes ago, 60 minutes long): open, with a closing time and server clock.
    started = now - timedelta(minutes=10)
    live_id, q = _online_test(campus, api, scheduled_date=f"{started:%Y-%m-%d}", start_time=f"{started:%H:%M}", duration_minutes=60)
    detail = student.get(f"/api/tests/{live_id}")
    assert detail.status_code == 200 and detail.data["test"]["closes_at"] and detail.data["server_time"]
    assert student.post(f"/api/tests/{live_id}/submit", {"answers": {q: "B"}}, format="json").status_code == 200

    # Finished (started 3 hours ago, 60 minutes long): answers refused, questions still viewable afterwards.
    ended = now - timedelta(hours=3)
    past_id, q = _online_test(campus, api, scheduled_date=f"{ended:%Y-%m-%d}", start_time=f"{ended:%H:%M}", duration_minutes=60)
    late = student.post(f"/api/tests/{past_id}/submit", {"answers": {q: "B"}}, format="json")
    assert late.status_code == 403 and "Time is over" in late.data["error"]
    assert student.get(f"/api/tests/{past_id}").status_code == 200


def test_student_test_list_includes_own_submission(campus, api):
    done_id, q = _online_test(campus, api)
    open_id, _ = _online_test(campus, api)
    student = api(campus.students[0].user)
    student.post(f"/api/tests/{done_id}/submit", {"answers": {q: "B"}}, format="json")

    rows = {t["id"]: t for t in student.get("/api/tests").data["tests"]}
    assert rows[done_id]["my_submission"]["marks_obtained"] == 1
    assert rows[open_id]["my_submission"] is None
    # Staff listings are unchanged (no per-student field).
    staff_rows = api(campus.teachers[0].user).get("/api/tests").data["tests"]
    assert all("my_submission" not in t for t in staff_rows)
