"""One test given to several classes is a single test every one of those classes sees."""

from datetime import date

from apps.accounts.models import Role
from apps.online_tests.models import OnlineTest

from .conftest import make_user
from .test_online_test_analysis import login


def test_one_test_for_several_classes(db, school_class, other_class, students):
    make_user("tch", Role.ADMIN)
    c = login("tch")
    r = c.post("/api/online-tests/", {
        "title": "Unit test", "mode": "OFFLINE", "class_ids": [school_class.id, other_class.id], "paper_id": "p1",
        "scheduled_date": date.today().isoformat(),
    }, format="json")
    assert r.status_code == 201, r.content
    assert OnlineTest.objects.count() == 1
    row = c.get("/api/online-tests/").json()["tests"][0]
    assert sorted(row["class_ids"]) == sorted([school_class.id, other_class.id])
    assert row["paper_id"] == "p1"
    # a student of either class sees it; a third class would not
    from rest_framework.test import APIClient
    from .conftest import PASSWORD
    for stu in (students[0], students[3]):
        sc = APIClient()
        assert sc.post("/api/auth/login", {"username": stu.user.username, "password": PASSWORD}, format="json").status_code == 200
        assert len(sc.get("/api/online-tests/").json()["tests"]) == 1


def test_leaderboard_counts_real_test_marks_with_accuracy(db, school_class, students):
    from apps.online_tests.models import OnlineTestQuestion, OnlineTestSubmission
    from django.utils import timezone

    make_user("tch2", Role.ADMIN)
    c = login("tch2")
    t = OnlineTest.objects.create(title="Unit 1", mode="ONLINE", school_class=school_class, scheduled_date=date.today(), total_marks=8)
    q1 = OnlineTestQuestion.objects.create(test=t, question_text="a", option_a="1", option_b="2", option_c="3", option_d="4", correct_option="A", marks=4)
    q2 = OnlineTestQuestion.objects.create(test=t, question_text="b", option_a="1", option_b="2", option_c="3", option_d="4", correct_option="B", marks=4)
    OnlineTestSubmission.objects.create(test=t, student=students[0], submitted_at=timezone.now(), marks_obtained=4,
                                        answers={str(q1.id): "A", str(q2.id): "C"}, stats={str(q1.id): {"secs": 30}, str(q2.id): {"secs": 30}})
    rows = c.get("/api/exams/leaderboard").json()["students"]
    assert len(rows) == 1 and rows[0]["marks"] == 4 and rows[0]["max_marks"] == 8 and rows[0]["percent"] == 50.0
    assert rows[0]["tests"] == 1 and rows[0]["accuracy"] == 50.0 and rows[0]["speed"] == 120


def test_exam_boards_rank_only_tests_named_for_that_exam(db, school_class, students):
    from apps.online_tests.models import OnlineTestSubmission
    from django.utils import timezone

    make_user("tch3", Role.ADMIN)
    c = login("tch3")
    neet = OnlineTest.objects.create(title="NEET Mock 1", mode="ONLINE", school_class=school_class, scheduled_date=date.today(), total_marks=100)
    other = OnlineTest.objects.create(title="Weekly Test", mode="ONLINE", school_class=school_class, scheduled_date=date.today(), total_marks=100)
    OnlineTestSubmission.objects.create(test=neet, student=students[0], submitted_at=timezone.now(), marks_obtained=60)
    OnlineTestSubmission.objects.create(test=other, student=students[0], submitted_at=timezone.now(), marks_obtained=10)
    OnlineTestSubmission.objects.create(test=other, student=students[1], submitted_at=timezone.now(), marks_obtained=90)
    rows = c.get("/api/exams/leaderboard?exam=NEET").json()["students"]
    assert [(r["id"], r["marks"], r["max_marks"]) for r in rows] == [(students[0].id, 60.0, 100.0)]
    assert c.get("/api/exams/leaderboard?exam=JEE").json()["students"] == []
    assert len(c.get("/api/exams/leaderboard").json()["students"]) == 2


def test_exam_family_comes_from_the_question_paper(db, school_class, students):
    from apps.online_tests.models import OnlineTestSubmission
    from django.utils import timezone
    from qpaper.models import Paper

    neet_paper = Paper.objects.create(name="Paper A", exam_label="NEET (UG) 2026 pattern", structure={"exam": "neet", "subjects": []})
    jee_paper = Paper.objects.create(name="Paper B", exam_label="JEE Main", structure={"exam": "jee-main", "subjects": []})
    make_user("tch4", Role.ADMIN)
    c = login("tch4")
    # the title says nothing about the exam; the paper decides
    t1 = OnlineTest.objects.create(title="Weekly 1", mode="ONLINE", school_class=school_class, scheduled_date=date.today(), total_marks=100, paper_id=str(neet_paper.id))
    t2 = OnlineTest.objects.create(title="Weekly 2", mode="ONLINE", school_class=school_class, scheduled_date=date.today(), total_marks=100, paper_id=str(jee_paper.id))
    OnlineTestSubmission.objects.create(test=t1, student=students[0], submitted_at=timezone.now(), marks_obtained=70)
    OnlineTestSubmission.objects.create(test=t2, student=students[1], submitted_at=timezone.now(), marks_obtained=80)
    assert [r["id"] for r in c.get("/api/exams/leaderboard?exam=NEET").json()["students"]] == [students[0].id]
    assert [r["id"] for r in c.get("/api/exams/leaderboard?exam=JEE").json()["students"]] == [students[1].id]
    assert c.get("/api/exams/leaderboard?exam=KCET").json()["students"] == []
