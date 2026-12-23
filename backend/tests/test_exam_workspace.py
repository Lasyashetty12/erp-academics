"""Exam Management, Duty requests, My exam duties, Invigilation scan and Exam seating on the shared models.

The key link: an invigilator must be free in the live timetable during the exam hours."""

from datetime import date, datetime, timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.academics.models import Department, Room, SchoolClass, StudentProfile, Subject, TeacherProfile
from apps.accounts.models import Role
from apps.campus.models import CalendarEvent
from apps.exams.models import ExamDuty, ExamPlan, ExamPlanSeat
from apps.timetable.models import PeriodSlot, TimetableEntry

from .conftest import make_user

MONDAY = date(2027, 1, 4)  # a Monday


def client_for(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


@pytest.fixture
def setup(db):
    office = make_user("examoffice", Role.EXAM_DEPARTMENT)
    exam_class = SchoolClass.objects.create(name="12 A", code="12A", academic_year="2026-27", standard="12")
    other_class = SchoolClass.objects.create(name="11 A", code="11A", academic_year="2026-27", standard="11")
    rooms = [Room.objects.create(name=f"10{i}", capacity=4) for i in range(1, 3)]
    students = []
    for i in range(1, 5):
        u = make_user(f"s{i}", Role.STUDENT, first_name=f"S{i}")
        students.append(StudentProfile.objects.create(user=u, school_class=exam_class, roll_number=i))
    hod_user = make_user("hodphy", Role.HOD, first_name="Hod", last_name="Phy")
    hod = TeacherProfile.objects.create(user=hod_user, employee_code="H1", department="Physics Department")
    Department.objects.create(name="Physics Department", code="PHY", hod=hod)
    t1 = TeacherProfile.objects.create(user=make_user("t1", Role.TEACHER, first_name="Busy"), employee_code="T1", department="Physics Department")
    t2 = TeacherProfile.objects.create(user=make_user("t2", Role.TEACHER, first_name="Free"), employee_code="T2", department="Physics Department")
    t3 = TeacherProfile.objects.create(user=make_user("t3", Role.TEACHER, first_name="Also"), employee_code="T3", department="Physics Department")
    # t1 teaches 11 A in period 1 on Mondays (09:00-10:00): busy during a 09:30 exam.
    PeriodSlot.objects.create(number=1, start_time="09:00", end_time="10:00")
    subj = Subject.objects.create(school_class=other_class, name="Physics", code="PHY", teacher=t1)
    TimetableEntry.objects.create(school_class=other_class, subject=subj, teacher=t1, room=rooms[0], day_of_week="Monday", period_number=1)
    # t3 teaches the exam class itself in that period: that lecture is cancelled, so t3 is free.
    subj2 = Subject.objects.create(school_class=exam_class, name="Physics", code="PHY", teacher=t3)
    TimetableEntry.objects.create(school_class=exam_class, subject=subj2, teacher=t3, room=rooms[1], day_of_week="Monday", period_number=1)
    return {"office": office, "class": exam_class, "rooms": rooms, "students": students, "hod": hod, "t1": t1, "t2": t2, "t3": t3}


def plan_body(s, day=MONDAY, start="09:30", name="Grand Test 4"):
    seats = [
        {"studentId": str(sp.id), "roomId": str(s["rooms"][i // 2].id), "bench": 1, "seat": 1 + i % 2, "label": f"1-1{'LR'[i % 2]}", "group": "2nd"}
        for i, sp in enumerate(s["students"])
    ]
    return {
        "plan": {"name": name, "date": day.isoformat(), "start": start, "durationMin": 120, "syllabus": "2nd", "pattern": "zigzag",
                 "sectionIds": [str(s["class"].id)], "roomIds": [str(r.id) for r in s["rooms"]], "demand": {"Physics": 2}},
        "seats": seats,
    }


def save_exam(s, **kw):
    c = client_for(s["office"])
    res = c.put("/api/exam-workspace/plan", plan_body(s, **kw), format="json")
    assert res.status_code == 200, res.content
    res = c.put("/api/exam-workspace/requests", {"requests": [{"dept": "Physics", "roomIds": [str(r.id) for r in s["rooms"]]}]}, format="json")
    assert res.status_code == 200, res.content
    return res.json()


@pytest.mark.django_db
def test_saving_an_exam_stores_plan_seats_requests_and_calendar(setup):
    state = save_exam(setup)
    assert state["plan"]["name"] == "Grand Test 4"
    assert state["plan"]["roomIds"] == [str(r.id) for r in setup["rooms"]]
    assert state["requests"][0]["dept"] == "Physics" and state["requests"][0]["count"] == 2
    assert state["requests"][0]["status"] == "pending"
    assert ExamPlanSeat.objects.count() == 4
    event = CalendarEvent.objects.get()
    assert event.event_type == "EXAM" and event.event_date == MONDAY


@pytest.mark.django_db
def test_only_exam_office_sets_up_exams(setup):
    res = client_for(setup["t2"].user).put("/api/exam-workspace/plan", plan_body(setup), format="json")
    assert res.status_code == 403


@pytest.mark.django_db
def test_seats_must_match_classes_and_rooms(setup):
    body = plan_body(setup)
    outsider = StudentProfile.objects.create(user=make_user("x", Role.STUDENT), school_class=SchoolClass.objects.get(code="11A"), roll_number=9)
    body["seats"][0]["studentId"] = str(outsider.id)
    res = client_for(setup["office"]).put("/api/exam-workspace/plan", body, format="json")
    assert res.status_code == 400


@pytest.mark.django_db
def test_hod_cannot_pick_a_teacher_who_has_a_lecture(setup):
    state = save_exam(setup)
    rid = state["requests"][0]["id"][2:]
    hod = client_for(setup["hod"].user)
    res = hod.post(f"/api/exam-workspace/requests/{rid}/assign", {"staffIds": [str(setup["t1"].id), str(setup["t2"].id)]}, format="json")
    assert res.status_code == 409
    assert "Busy" in res.json()["error"] and "11 A" in res.json()["error"]
    # t3's own lecture is with the exam class, which is cancelled, so t3 is free.
    res = hod.post(f"/api/exam-workspace/requests/{rid}/assign", {"staffIds": [str(setup["t2"].id), str(setup["t3"].id)]}, format="json")
    assert res.status_code == 200, res.content
    req = res.json()["requests"][0]
    assert req["status"] == "assigned" and req["staffIds"] == [str(setup["t2"].id), str(setup["t3"].id)]
    # the HOD was asked in the bell, and each picked teacher hears about the duty there
    bell = hod.get("/api/notifications/me").json()
    assert [n["link_tab"] for n in bell["notifications"]] == ["invigilator-requests", "exam-management"]  # the duty request, and the exam itself
    t2 = client_for(setup["t2"].user)
    mine = t2.get("/api/notifications/me").json()
    assert mine["notifications"][0]["title"].startswith("Invigilation duty")
    assert mine["notifications"][1]["title"].startswith("Exam scheduled")
    assert t2.post("/api/notifications/read-all").status_code == 200
    assert t2.get("/api/notifications/me").json()["unreadCount"] == 0


@pytest.mark.django_db
def test_a_busy_teacher_is_free_when_the_exam_is_after_their_lecture(setup):
    state = save_exam(setup, start="10:00")
    rid = state["requests"][0]["id"][2:]
    res = client_for(setup["hod"].user).post(f"/api/exam-workspace/requests/{rid}/assign", {"staffIds": [str(setup["t1"].id), str(setup["t2"].id)]}, format="json")
    assert res.status_code == 200, res.content


@pytest.mark.django_db
def test_only_the_departments_hod_assigns(setup):
    state = save_exam(setup)
    rid = state["requests"][0]["id"][2:]
    other_hod = TeacherProfile.objects.create(user=make_user("hodchem", Role.HOD), employee_code="H2", department="Chemistry Department")
    Department.objects.create(name="Chemistry Department", code="CHEM", hod=other_hod)
    res = client_for(other_hod.user).post(f"/api/exam-workspace/requests/{rid}/assign", {"staffIds": [str(setup["t2"].id), str(setup["t3"].id)]}, format="json")
    assert res.status_code == 403


@pytest.mark.django_db
def test_a_teacher_cannot_invigilate_two_overlapping_exams(setup):
    state = save_exam(setup)
    rid = state["requests"][0]["id"][2:]
    client_for(setup["hod"].user).post(f"/api/exam-workspace/requests/{rid}/assign", {"staffIds": [str(setup["t2"].id), str(setup["t3"].id)]}, format="json")
    # A second exam at the same time in other rooms.
    rooms = [Room.objects.create(name=f"20{i}", capacity=4) for i in range(1, 3)]
    other = ExamPlan.objects.create(name="Other exam", date=MONDAY, start_time=datetime.strptime("10:00", "%H:%M").time(), duration_min=60)
    from apps.exams.models import ExamDutyRequest, ExamPlanRoom

    for i, r in enumerate(rooms):
        ExamPlanRoom.objects.create(plan=other, room=r, position=i)
    req = ExamDutyRequest.objects.create(plan=other, department="Physics")
    for i, r in enumerate(rooms):
        ExamDuty.objects.create(plan=other, request=req, room=r, position=i)
    res = client_for(setup["office"]).post(f"/api/exam-workspace/requests/{req.id}/assign", {"staffIds": [str(setup["t2"].id), str(setup["hod"].id)]}, format="json")
    assert res.status_code == 409 and "Grand Test 4" in res.json()["error"]


@pytest.mark.django_db
def test_room_clash_between_exams_is_refused(setup):
    save_exam(setup)
    body = plan_body(setup, name="Another")
    res = client_for(setup["office"]).put("/api/exam-workspace/plan", body, format="json")
    assert res.status_code == 400 and "already used by Grand Test 4" in res.json()["error"]


@pytest.mark.django_db
def test_notes_reach_the_right_people(setup):
    save_exam(setup)
    office = client_for(setup["office"])
    office.post("/api/exam-workspace/notes", {"notes": [
        {"to": "hod", "dept": "Physics", "text": "Pick 2 faculty"},
        {"to": "staff", "staffId": str(setup["t2"].id), "text": "Your duty"},
        {"to": "exam", "text": "Asked HODs"},
    ]}, format="json")
    texts = lambda u: [n["text"] for n in client_for(u).get("/api/exam-workspace/state").json()["notes"]]  # noqa: E731
    assert texts(setup["hod"].user) == ["Pick 2 faculty"]
    assert texts(setup["t2"].user) == ["Your duty"]
    assert texts(setup["t1"].user) == []
    assert texts(setup["office"]) == ["Asked HODs"]
    note_id = client_for(setup["t2"].user).get("/api/exam-workspace/state").json()["notes"][0]["id"]
    client_for(setup["t2"].user).post("/api/exam-workspace/notes/read", {"ids": [note_id]}, format="json")
    assert client_for(setup["t2"].user).get("/api/exam-workspace/state").json()["notes"][0]["read"] is True


def _assigned(setup, day):
    state = save_exam(setup, day=day, start=(timezone.localtime() - timedelta(minutes=10)).strftime("%H:%M"))
    rid = state["requests"][0]["id"][2:]
    res = client_for(setup["office"]).post(f"/api/exam-workspace/requests/{rid}/assign", {"staffIds": [str(setup["t2"].id), str(setup["hod"].id)]}, format="json")
    assert res.status_code == 200, res.content
    return ExamDuty.objects.get(teacher=setup["t2"])


@pytest.mark.django_db
def test_duty_qr_scan_marks_the_invigilator_present(setup):
    duty = _assigned(setup, timezone.localdate())
    teacher = client_for(setup["t2"].user)
    duties = teacher.get("/api/exam-management/my-duties").json()["duties"]
    assert duties[0]["assignment_id"] == str(duty.id) and duties[0]["room_number"] == "101"
    token = teacher.post(f"/api/exam-management/duties/{duty.id}/qr-token").json()["token"]
    floor = make_user("floor", Role.FLOOR_ATTENDER)
    assert client_for(setup["t1"].user).post("/api/exam-management/invigilation-scan", {"token": token}, format="json").status_code == 403
    res = client_for(floor).post("/api/exam-management/invigilation-scan", {"token": token}, format="json")
    assert res.status_code == 200 and res.json()["teacherName"] == "Free" and res.json()["alreadyMarked"] is False
    duty.refresh_from_db()
    assert duty.attendance == "PRESENT"
    # The used code cannot be scanned again, and no new code is given.
    assert client_for(floor).post("/api/exam-management/invigilation-scan", {"token": token}, format="json").status_code == 404
    assert teacher.post(f"/api/exam-management/duties/{duty.id}/qr-token").status_code == 409


@pytest.mark.django_db
def test_qr_is_closed_on_other_days(setup):
    duty = _assigned(setup, timezone.localdate() + timedelta(days=3))
    assert client_for(setup["t2"].user).post(f"/api/exam-management/duties/{duty.id}/qr-token").status_code == 409


@pytest.mark.django_db
def test_invigilator_marks_only_their_room(setup):
    duty = _assigned(setup, timezone.localdate())
    teacher = client_for(setup["t2"].user)
    seating = teacher.get(f"/api/exam-management/sessions/{duty.plan_id}/seating").json()["seating"]
    mine = [s for s in seating if s["room_number"] == "101"]
    theirs = [s for s in seating if s["room_number"] == "102"]
    assert len(mine) == 2 and mine[0]["attendance_status"] == "PENDING"
    url = f"/api/exam-management/sessions/{duty.plan_id}/attendance"
    assert teacher.post(url, {"allocation_id": mine[0]["id"], "status": "ABSENT"}, format="json").status_code == 200
    assert teacher.post(url, {"allocation_id": theirs[0]["id"], "status": "PRESENT"}, format="json").status_code == 403
    res = teacher.post(url + "/bulk", {"room_id": str(duty.room_id), "updates": [{"allocation_id": mine[1]["id"], "status": "PRESENT"}]}, format="json")
    assert res.status_code == 200
    # The Exam Management live view reads the same marks.
    marks = client_for(setup["office"]).get("/api/exam-workspace/state").json()["attendance"]
    assert sorted(marks.values()) == ["absent", "present"]
    # A teacher without a duty in this exam cannot open its seating.
    assert client_for(setup["t1"].user).get(f"/api/exam-management/sessions/{duty.plan_id}/seating").status_code == 403


@pytest.mark.django_db
def test_student_sees_own_seat(setup):
    save_exam(setup, day=timezone.localdate() + timedelta(days=1))
    sp = setup["students"][2]
    rows = client_for(sp.user).get("/api/exam-management/my-seating").json()["seating"]
    assert len(rows) == 1 and rows[0]["room_number"] == "102" and rows[0]["seat_number"] == 1
    assert client_for(setup["t2"].user).get("/api/exam-management/my-seating").status_code == 403


@pytest.mark.django_db
def test_removing_the_exam_removes_its_calendar_date(setup):
    save_exam(setup)
    client_for(setup["office"]).delete("/api/exam-workspace/plan")
    assert ExamPlan.objects.count() == 0 and CalendarEvent.objects.count() == 0


def test_exam_papers_come_from_the_question_paper_generator(setup):
    from qpaper.models import Paper

    s = setup
    other = SchoolClass.objects.get(code="11A")
    long_paper = Paper.objects.create(name="Physics 2nd PU", duration_min=180, klass="12", structure={"subjects": []})
    short_paper = Paper.objects.create(name="Physics 1st PU", duration_min=90, klass="11", structure={"subjects": []})
    c = client_for(s["office"])
    body = plan_body(s)
    body["plan"]["sectionIds"] = [str(s["class"].id), str(other.id)]
    body["plan"]["papers"] = [
        {"id": str(long_paper.id), "sectionIds": [str(s["class"].id)]},
        {"id": str(short_paper.id), "sectionIds": [str(other.id)]},
    ]
    res = c.put("/api/exam-workspace/plan", body, format="json")
    assert res.status_code == 200, res.content
    plan = res.json()["plan"]
    assert plan["durationMin"] == 180  # the longest paper decides, not the 120 sent
    assert [(p["name"], p["durationMin"], p["sectionIds"]) for p in plan["papers"]] == [
        ("Physics 2nd PU", 180, [str(s["class"].id)]), ("Physics 1st PU", 90, [str(other.id)])]
    # a class in two papers, a class without a paper, and a deleted paper are refused
    clash = {**body, "plan": {**body["plan"], "papers": [{"id": str(long_paper.id), "sectionIds": [str(s["class"].id), str(other.id)]}, {"id": str(short_paper.id), "sectionIds": [str(other.id)]}]}}
    assert c.put("/api/exam-workspace/plan", clash, format="json").status_code == 400
    missing = {**body, "plan": {**body["plan"], "papers": [{"id": str(long_paper.id), "sectionIds": [str(s["class"].id)]}]}}
    assert c.put("/api/exam-workspace/plan", missing, format="json").status_code == 400
    gone = {**body, "plan": {**body["plan"], "papers": [{"id": "00000000-0000-0000-0000-000000000000", "sectionIds": [str(s["class"].id), str(other.id)]}]}}
    assert c.put("/api/exam-workspace/plan", gone, format="json").status_code == 400
    # the exam office can list the saved papers
    assert c.get("/api/qpaper/papers/").status_code == 200


def test_saving_an_exam_puts_its_tests_in_each_classes_tests_at_once(setup):
    from apps.online_tests.models import OnlineTest, OnlineTestSubmission
    from qpaper.models import Paper, QuestionSnapshot

    s = setup
    snap = {"kind": "single", "text": "Pressure $p$ [[img:0]]", "images": ["/media/a.png"], "chapter": "Fluids", "topic": "Bernoulli",
            "options": [{"text": "1", "images": []}, {"text": "", "images": ["/media/o.png"]}, {"text": "3", "images": []}, {"text": "4", "images": []}],
            "answer": "B", "solution": "Because.", "solutionImages": []}
    QuestionSnapshot.objects.create(key="K1", data=snap)
    QuestionSnapshot.objects.create(key="K2", data={**snap, "kind": "multi"})  # not a single-answer question: left out
    paper = Paper.objects.create(
        name="Physics", duration_min=90, klass="12",
        structure={"subjects": [{"name": "Physics", "sections": [{"id": "s1", "type": "single", "count": 2, "marking": {"full": 4}}]}]},
        slots={"s1": ["K1", "K2"]},
    )
    c = client_for(s["office"])
    body = plan_body(s)
    body["plan"]["papers"] = [{"id": str(paper.id), "sectionIds": [str(s["class"].id)]}]
    assert c.put("/api/exam-workspace/plan", body, format="json").status_code == 200
    t = OnlineTest.objects.get()
    assert (t.school_class_id, t.mode, t.duration_minutes, t.title) == (s["class"].id, "ONLINE", 90, body["plan"]["name"])
    assert t.scheduled_date.isoformat() == body["plan"]["date"] and t.total_marks == 4
    q = t.questions.get()
    assert (q.correct_option, q.chapter, q.concept, q.subject_name, q.images, q.option_b) == ("B", "Fluids", "Bernoulli", "Physics", ["/media/a.png"], "[[img:0]]")
    # saving again changes nothing twice; a test students have written is never removed
    assert c.put("/api/exam-workspace/plan", body, format="json").status_code == 200 and OnlineTest.objects.count() == 1
    assert OnlineTestSubmission.objects.create(test=t, student=s["students"][0], marks_obtained=0, answers={}, submitted_at=t.created_at).pk
    assert c.delete("/api/exam-workspace/plan").status_code == 200
    assert OnlineTest.objects.count() == 1 and OnlineTest.objects.get().exam_plan_id is None
