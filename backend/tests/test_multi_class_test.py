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
