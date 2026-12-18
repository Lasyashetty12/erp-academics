"""Reported issues (/api/floor-issues/*): anyone can raise one; admins and principals see all and forward them."""
from __future__ import annotations

from django.db.models import Q
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.issues import (
    ROLE_GROUPS,
    forward_issue,
    is_manager,
    person_detail,
    person_group,
    raise_issue,
    set_issue_status,
)
from apps.academics.models import FloorIssue
from apps.accounts.models import User
from apps.common.audit import log_audit
from apps.common.permissions import IsAdminOrPrincipal, branch_for
from apps.common.storage import PhotoError, save_uploaded_photo

RECIPIENT_LIMIT = 50


def _error(message: str, code: int = status.HTTP_400_BAD_REQUEST) -> Response:
    return Response({"error": message}, status=code)


def _visible_issues(user, requested_branch=None):
    """Admins and principals see the whole branch; everyone else what they raised or were forwarded."""
    qs = FloorIssue.objects.select_related("room", "assigned_to", "reported_by", "grievance", "maintenance_request")
    if is_manager(user):
        return qs.filter(branch_id=branch_for(user, requested_branch))
    return qs.filter(Q(reported_by=user) | Q(assigned_to=user))


def _find(user, issue_id: str) -> FloorIssue | None:
    issue = FloorIssue.objects.filter(id=issue_id).only("branch_id").first()
    return _visible_issues(user, issue.branch_id).filter(id=issue_id).first() if issue else None


def _people(user, requested_branch=None):
    """Active people of the branch an issue can be sent to."""
    return User.objects.filter(branch_id=branch_for(user, requested_branch), is_active=True).exclude(id=user.id)


def _serialize(issue: FloorIssue, user) -> dict:
    location = issue.location
    if not location and issue.floor is not None:
        location = f"Floor {issue.floor}" + (f", Room {issue.room.room_number}" if issue.room else "")
    return {
        "id": issue.id,
        "title": issue.title or issue.category.replace("_", " ").capitalize(),
        "category": issue.category,
        "description": issue.description,
        "location": location,
        "photo_url": issue.photo_url,
        "status": issue.status,
        "reporter_name": issue.reporter_name or (issue.reported_by.name if issue.reported_by else "Unknown"),
        "reporter_group": issue.reporter_group or (person_group(issue.reported_by) if issue.reported_by else ""),
        "reporter_detail": issue.reporter_detail,
        "assigned_to_name": issue.assigned_to.name if issue.assigned_to else None,
        "is_mine": issue.reported_by_id == user.id,
        "can_update": is_manager(user) or issue.assigned_to_id == user.id,
        "can_forward": is_manager(user),
        "is_demo": issue.is_demo,
        "created_at": issue.created_at,
        "resolved_at": issue.resolved_at,
    }


class IssueListCreateView(APIView):
    permission_classes = (IsAuthenticated,)
    parser_classes = (JSONParser, MultiPartParser, FormParser)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["issues"])
    def get(self, request):
        issues = _visible_issues(request.user, request.query_params.get("branch_id")).order_by("-created_at")
        return Response({"issues": [_serialize(i, request.user) for i in issues]})

    @extend_schema(responses={"201": serializers.DictField()}, tags=["issues"])
    def post(self, request):
        data, user = request.data, request.user
        title = str(data.get("title") or "").strip()
        description = str(data.get("description") or "").strip()
        if not title or len(title) > 160:
            return _error("Enter what the issue is, in up to 160 characters.")
        if not description:
            return _error("Describe the problem.")
        branch_id = branch_for(user, data.get("branch_id"))
        if not branch_id:
            return _error("Your account is not linked to a college branch.")
        person = None
        if data.get("assigned_to"):
            if not is_manager(user):
                return _error("Your issue goes to the college office, who will forward it.", status.HTTP_403_FORBIDDEN)
            person = _people(user, branch_id).filter(id=data["assigned_to"]).first()
            if not person:
                return _error("That person was not found.", status.HTTP_404_NOT_FOUND)
        photo_url = None
        if request.FILES.get("photo"):
            try:
                photo_url = save_uploaded_photo("issue_photos", request.FILES["photo"])
            except PhotoError as exc:
                return _error(str(exc))
        issue = raise_issue(
            user, branch_id=branch_id, title=title, description=description, assigned_to=person, photo_url=photo_url,
            category=str(data.get("category") or "OTHER")[:64], location=str(data.get("location") or "").strip()[:160],
        )
        log_audit(request, "ISSUE_REPORTED", "floor_issues", issue.id, {"title": issue.title, "category": issue.category})
        return Response({"issue": _serialize(issue, user)}, status=status.HTTP_201_CREATED)


class IssueRecipientsView(APIView):
    """People an admin can send or forward an issue to, filtered by department and name."""

    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["issues"])
    def get(self, request):
        people = _people(request.user, request.query_params.get("branch_id"))
        group = request.query_params.get("group")
        if group:
            people = people.filter(role__in=[role for role, g in ROLE_GROUPS.items() if g == group])
        search = (request.query_params.get("search") or "").strip()
        if search:
            people = people.filter(Q(name__icontains=search) | Q(username__icontains=search))
        people = people.select_related(
            "teacher_profile__department", "non_teaching_profile__department", "student_profile__class_ref", "student_profile__section"
        ).order_by("name")[: RECIPIENT_LIMIT + 1]
        rows = [{"id": p.id, "name": p.name, "group": person_group(p), "detail": person_detail(p)} for p in people]
        return Response({"people": rows[:RECIPIENT_LIMIT], "more": len(rows) > RECIPIENT_LIMIT})


class IssueDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @staticmethod
    def _detail(issue: FloorIssue, user) -> dict:
        history = [
            {"id": u.id, "action": u.action, "actor_name": u.actor_name, "to_name": u.to_name, "note": u.note, "created_at": u.created_at}
            for u in issue.updates.order_by("created_at")
        ]
        return {"issue": {**_serialize(issue, user), "history": history}}

    @extend_schema(responses={"200": serializers.DictField()}, tags=["issues"])
    def get(self, request, issue_id: str):
        issue = _find(request.user, issue_id)
        if not issue:
            return _error("Issue not found.", status.HTTP_404_NOT_FOUND)
        return Response(self._detail(issue, request.user))

    @extend_schema(responses={"200": serializers.DictField()}, tags=["issues"])
    def put(self, request, issue_id: str):
        issue = _find(request.user, issue_id)
        if not issue:
            return _error("Issue not found.", status.HTTP_404_NOT_FOUND)
        if not (is_manager(request.user) or issue.assigned_to_id == request.user.id):
            return _error("Only the person handling this issue can change it.", status.HTTP_403_FORBIDDEN)
        new_status = (request.data or {}).get("status")
        if new_status not in FloorIssue.Status.values:
            return _error("status must be OPEN, IN_PROGRESS or RESOLVED.")
        set_issue_status(issue, request.user, new_status)
        log_audit(request, "ISSUE_UPDATED", "floor_issues", issue.id, {"status": new_status})
        return Response(self._detail(issue, request.user))


class IssueForwardView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["issues"])
    def post(self, request, issue_id: str):
        issue = _find(request.user, issue_id)
        if not issue:
            return _error("Issue not found.", status.HTTP_404_NOT_FOUND)
        if issue.status == FloorIssue.Status.RESOLVED:
            return _error("This issue is already solved. Open it again to forward it.", status.HTTP_409_CONFLICT)
        data = request.data or {}
        person = _people(request.user, issue.branch_id).filter(id=data.get("to")).first()
        if not person:
            return _error("Choose who to forward this issue to.")
        if issue.assigned_to_id == person.id:
            return _error(f"This issue is already with {person.name}.", status.HTTP_409_CONFLICT)
        forward_issue(issue, request.user, person, str(data.get("note") or "").strip()[:1000])
        log_audit(request, "ISSUE_FORWARDED", "floor_issues", issue.id, {"to": person.id})
        return Response(IssueDetailView._detail(issue, request.user))
