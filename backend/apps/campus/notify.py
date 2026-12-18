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
