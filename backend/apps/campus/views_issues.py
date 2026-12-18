"""Reported issues (/api/floor-issues/*): anyone signed in can raise one; the principal and admin see them all
and forward them to a person, who can then mark them in progress or solved. Shapes match ReportingIssues.tsx."""

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.views_people import save_posted_photo
from apps.accounts.models import Role, User

from .common import IsOffice, IsSignedIn, error
from .models import FloorIssue, IssueUpdate

MANAGERS = (Role.ADMIN, Role.PRINCIPAL)
RECIPIENT_LIMIT = 50
ROLE_GROUPS = {
    Role.STUDENT: "STUDENT",
    Role.PARENT: "PARENT",
    Role.TEACHER: "TEACHING",
    Role.HOD: "TEACHING",
    Role.STAFF: "NON_TEACHING",
    Role.FLOOR_ATTENDER: "NON_TEACHING",
    Role.GATE_STAFF: "NON_TEACHING",
    Role.WARDEN: "HOSTEL",
    Role.HEAD_WARDEN: "HOSTEL",
    Role.EXAM_DEPARTMENT: "EXAM",
    Role.ADMIN: "OFFICE",
    Role.PRINCIPAL: "OFFICE",
}


def is_manager(user):
    return user.role in MANAGERS


def person_group(user):
    return ROLE_GROUPS.get(user.role, "OFFICE")


def person_detail(user):
    """The line under a name: a student's class, a teacher's department, or the job."""
    if user.role == Role.STUDENT:
        sp = getattr(user, "student_profile", None)
        if sp is None:
            return ""
        place = sp.school_class.name
        return f"{place}, hostel resident" if sp.residence_status == "RESIDENT" else place
    job = Role(user.role).label if user.role in Role.values else user.role
    tp = getattr(user, "teacher_profile", None)
    if tp is not None and (tp.department or tp.staff_category):
        return f"{job}, {tp.department or tp.staff_category}"[:160]
    return job


def _visible(user):
    qs = FloorIssue.objects.select_related("assigned_to", "reported_by")
    if is_manager(user):
        return qs
    return qs.filter(Q(reported_by=user) | Q(assigned_to=user))


def _log(issue, actor, action, to_name="", note=""):
    IssueUpdate.objects.create(issue=issue, action=action, actor_name=actor.full_name, to_name=to_name, note=note)


def serialize_issue(issue, user):
    return {
        "id": str(issue.id),
        "title": issue.title,
        "category": issue.category,
        "description": issue.description,
        "location": issue.location,
        "photo_url": issue.photo_url or None,
        "status": issue.status,
        "reporter_name": issue.reporter_name or (issue.reported_by.full_name if issue.reported_by else "Unknown"),
        "reporter_group": issue.reporter_group,
        "reporter_detail": issue.reporter_detail,
        "assigned_to_name": issue.assigned_to.full_name if issue.assigned_to else None,
        "is_mine": issue.reported_by_id == user.id,
        "can_update": is_manager(user) or issue.assigned_to_id == user.id,
        "can_forward": is_manager(user),
        "is_demo": False,
        "created_at": issue.created_at.isoformat(),
        "resolved_at": issue.resolved_at.isoformat() if issue.resolved_at else None,
    }


def _detail(issue, user):
    history = [
        {"id": str(u.id), "action": u.action, "actor_name": u.actor_name, "to_name": u.to_name, "note": u.note,
         "created_at": u.created_at.isoformat()}
        for u in issue.updates.all()
    ]
    return {"issue": {**serialize_issue(issue, user), "history": history}}


def _people(user):
    return User.objects.filter(is_active=True).exclude(id=user.id)


class IssueListView(APIView):
    permission_classes = [IsSignedIn]
    parser_classes = (JSONParser, MultiPartParser, FormParser)

    def get(self, request):
        return Response({"issues": [serialize_issue(i, request.user) for i in _visible(request.user)]})

    def post(self, request):
        data, user = request.data, request.user
        title = str(data.get("title") or "").strip()
        description = str(data.get("description") or "").strip()
        if not title or len(title) > 160:
            return error("Enter what the issue is, in up to 160 characters.")
        if not description:
            return error("Describe the problem.")
        person = None
        if data.get("assigned_to"):
            if not is_manager(user):
                return error("Your issue goes to the college office, who will forward it.", status.HTTP_403_FORBIDDEN)
            pid = str(data.get("assigned_to"))
            person = _people(user).filter(pk=pid).first() if pid.isdigit() else None
            if person is None:
                return error("That person was not found.", status.HTTP_404_NOT_FOUND)
        photo_url = ""
        if request.FILES.get("photo"):
            photo_url, refused = save_posted_photo(request)
            if refused:
                return refused
        with transaction.atomic():
            issue = FloorIssue.objects.create(
                title=title, description=description[:5000], category=str(data.get("category") or "OTHER")[:64],
                location=str(data.get("location") or "").strip()[:160], photo_url=photo_url or "",
                reported_by=user, reporter_name=user.full_name, reporter_group=person_group(user),
                reporter_detail=person_detail(user), assigned_to=person,
            )
            _log(issue, user, "REPORTED", person.full_name if person else "")
        return Response({"issue": serialize_issue(issue, user)}, status=status.HTTP_201_CREATED)


class IssueRecipientsView(APIView):
    permission_classes = [IsOffice]

    def get(self, request):
        people = _people(request.user)
        group = request.query_params.get("group")
        if group:
            people = people.filter(role__in=[r for r, g in ROLE_GROUPS.items() if g == group])
        search = (request.query_params.get("search") or "").strip()
        if search:
            people = people.filter(Q(first_name__icontains=search) | Q(last_name__icontains=search) | Q(username__icontains=search))
        people = list(people.order_by("first_name", "username")[: RECIPIENT_LIMIT + 1])
        rows = [{"id": str(p.id), "name": p.full_name, "group": person_group(p), "detail": person_detail(p)} for p in people]
        return Response({"people": rows[:RECIPIENT_LIMIT], "more": len(rows) > RECIPIENT_LIMIT})


class IssueDetailView(APIView):
    permission_classes = [IsSignedIn]

    def get(self, request, pk):
        issue = _visible(request.user).filter(pk=pk).first()
        if issue is None:
            return error("Issue not found.", status.HTTP_404_NOT_FOUND)
        return Response(_detail(issue, request.user))

    def put(self, request, pk):
        user = request.user
        issue = _visible(user).filter(pk=pk).first()
        if issue is None:
            return error("Issue not found.", status.HTTP_404_NOT_FOUND)
        if not (is_manager(user) or issue.assigned_to_id == user.id):
            return error("Only the person handling this issue can change it.", status.HTTP_403_FORBIDDEN)
        new_status = (request.data or {}).get("status")
        if new_status not in FloorIssue.Status.values:
            return error("status must be OPEN, IN_PROGRESS or RESOLVED.")
        if new_status != issue.status:
            with transaction.atomic():
                issue.status = new_status
                issue.resolved_at = timezone.now() if new_status == FloorIssue.Status.RESOLVED else None
                issue.save(update_fields=["status", "resolved_at", "updated_at"])
                _log(issue, user, new_status)
        return Response(_detail(issue, user))


class IssueForwardView(APIView):
    permission_classes = [IsOffice]

    def post(self, request, pk):
        issue = FloorIssue.objects.filter(pk=pk).first()
        if issue is None:
            return error("Issue not found.", status.HTTP_404_NOT_FOUND)
        if issue.status == FloorIssue.Status.RESOLVED:
            return error("This issue is already solved. Open it again to forward it.", status.HTTP_409_CONFLICT)
        data = request.data or {}
        pid = str(data.get("to") or "")
        person = _people(request.user).filter(pk=pid).first() if pid.isdigit() else None
        if person is None:
            return error("Choose who to forward this issue to.")
        if issue.assigned_to_id == person.id:
            return error(f"This issue is already with {person.full_name}.", status.HTTP_409_CONFLICT)
        with transaction.atomic():
            issue.assigned_to = person
            issue.save(update_fields=["assigned_to", "updated_at"])
            _log(issue, request.user, "FORWARDED", person.full_name, str(data.get("note") or "").strip()[:1000])
        return Response(_detail(issue, request.user))
