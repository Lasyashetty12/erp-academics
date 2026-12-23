"""Puts a line in someone's bell. Never fails the request that caused it."""

import logging

from .models import Notification

log = logging.getLogger(__name__)


def notify(users, title, message="", link_tab=""):
    rows = [Notification(user=u, title=title[:255], message=message, link_tab=link_tab[:64]) for u in users if u is not None]
    try:
        Notification.objects.bulk_create(rows)
    except Exception:  # a bell line is never worth failing the real change
        log.exception("Could not save notifications")


def users_with_roles(roles=None, exclude=None):
    """Active users with one of these roles (None = everyone), without the person who caused it."""
    from django.contrib.auth import get_user_model

    qs = get_user_model().objects.filter(is_active=True)
    if roles:
        qs = qs.filter(role__in=list(roles))
    if exclude is not None:
        qs = qs.exclude(pk=getattr(exclude, "pk", exclude))
    return list(qs)


def students_of(class_ids, exclude=None):
    """The sign-in users of the students in these classes."""
    from apps.academics.models import StudentProfile

    rows = StudentProfile.objects.filter(school_class_id__in=list(class_ids), user__is_active=True).select_related("user")
    return [s.user for s in rows if exclude is None or s.user_id != getattr(exclude, "pk", exclude)]
