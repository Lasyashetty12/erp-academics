"""Reported issues: who raised one, who it is with, and keeping linked hostel requests in step."""
from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.academics.models import FloorIssue, IssueUpdate
from apps.accounts.models import User, UserRole
from apps.core.views import create_notification
from apps.workers.tasks import dispatch_async, send_push_to_users_task

MANAGER_ROLES = ("ADMIN", "PRINCIPAL")
LINK_TAB = "floor-issues"

Group = FloorIssue.ReporterGroup
ROLE_GROUPS = {
    "STUDENT": Group.STUDENT,
    "PARENT": Group.PARENT,
    "TEACHER": Group.TEACHING,
    "HOD": Group.TEACHING,
    "NON_TEACHING_STAFF": Group.NON_TEACHING,
    "FLOOR_ATTENDER": Group.NON_TEACHING,
    "GATE_STAFF": Group.NON_TEACHING,
    "WARDEN": Group.HOSTEL,
    "HEAD_WARDEN": Group.HOSTEL,
    "EXAM_DEPARTMENT": Group.EXAM,
    "ADMIN": Group.OFFICE,
    "PRINCIPAL": Group.OFFICE,
}


def is_manager(user) -> bool:
    return user.role in MANAGER_ROLES


def person_group(user) -> str:
    return ROLE_GROUPS.get(user.role, Group.OFFICE)


def person_detail(user) -> str:
    """The line under a name: a student's class, a teacher's department, or the job."""
    if user.role == "STUDENT":
        sp = getattr(user, "student_profile", None)
        if not sp:
            return ""
        place = f"{sp.class_ref.name} - {sp.section.name}"
        return f"{place}, hostel resident" if sp.residence_status == "RESIDENT" else place
    if user.role == "PARENT":
        names = ", ".join(user.children_profiles.order_by("name").values_list("name", flat=True))
        return f"Parent of {names}"[:160] if names else ""
    job = UserRole(user.role).label if user.role in UserRole.values else user.role
    profile = getattr(user, "teacher_profile", None) or getattr(user, "non_teaching_profile", None)
    if profile and profile.department:
        return f"{job}, {profile.department.name}"[:160]
    return user.staff_category or job


def notify(user_ids, title: str, message: str, issue_id: str) -> None:
    ids = [uid for uid in dict.fromkeys(user_ids) if uid]
    for uid in ids:
        create_notification(uid, title, message, LINK_TAB)
    if ids:
        dispatch_async(send_push_to_users_task, ids, {"title": title, "body": message, "data": {"type": "issue", "id": issue_id}})


def _log(issue: FloorIssue, actor, action: str, to_name: str = "", note: str = "") -> None:
    IssueUpdate.objects.create(issue=issue, actor=actor, actor_name=actor.name, action=action, to_name=to_name, note=note)


def raise_issue(user, *, branch_id: str, title: str, description: str, assigned_to: User | None = None, **fields) -> FloorIssue:
    """Save a new issue and tell the person it was sent to, or every admin and principal of the branch."""
    with transaction.atomic():
        issue = FloorIssue.objects.create(
            branch_id=branch_id, title=title[:160], description=description, assigned_to=assigned_to,
            reported_by=user, reporter_name=user.name, reporter_group=person_group(user), reporter_detail=person_detail(user),
            **fields,
        )
        _log(issue, user, IssueUpdate.Action.REPORTED, assigned_to.name if assigned_to else "")
    if assigned_to:
        receivers = [assigned_to.id]
    else:
        receivers = User.objects.filter(branch_id=branch_id, role__in=MANAGER_ROLES, is_active=True).exclude(id=user.id).values_list("id", flat=True)
    notify(receivers, "New issue reported", f"{user.name}: {issue.title}", issue.id)
    return issue


def forward_issue(issue: FloorIssue, actor, person: User, note: str) -> None:
    with transaction.atomic():
        issue.assigned_to = person
        issue.save(update_fields=["assigned_to"])
        _log(issue, actor, IssueUpdate.Action.FORWARDED, person.name, note)
    notify([person.id], "Issue forwarded to you", f"{actor.name} forwarded: {issue.title}", issue.id)


def set_issue_status(issue: FloorIssue, actor, new_status: str) -> None:
    """Change the status, also on the hostel complaint or repair request the issue came from."""
    if issue.status == new_status:
        return
    resolved_at = timezone.now() if new_status == FloorIssue.Status.RESOLVED else None
    with transaction.atomic():
        issue.status, issue.resolved_at = new_status, resolved_at
        issue.save(update_fields=["status", "resolved_at"])
        _log(issue, actor, new_status)
        if issue.grievance:
            issue.grievance.status = new_status
            issue.grievance.responded_by, issue.grievance.responded_at = actor, timezone.now()
            issue.grievance.save(update_fields=["status", "responded_by", "responded_at"])
        if issue.maintenance_request:
            issue.maintenance_request.status, issue.maintenance_request.resolved_at = new_status, resolved_at
            issue.maintenance_request.save(update_fields=["status", "resolved_at"])
    if issue.reported_by_id and issue.reported_by_id != actor.id:
        words = {"OPEN": "was opened again", "IN_PROGRESS": "is being worked on", "RESOLVED": "has been solved"}[new_status]
        notify([issue.reported_by_id], "Update on your issue", f"{issue.title} {words}.", issue.id)
