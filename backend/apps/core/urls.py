"""Core domain URL patterns mounted directly under /api/*."""
from django.urls import path

from apps.core.views import (
    AnnouncementDeleteView,
    AnnouncementListCreateView,
    AuditLogListView,
    BranchListView,
    BranchMetaView,
    BrandingView,
    CalendarDetailView,
    CalendarListCreateView,
    MyNotificationsView,
    NotificationCreateView,
    NotificationReadAllView,
    NotificationReadView,
    PushStatusView,
    PushSubscribeView,
    PushUnsubscribeView,
    VapidPublicKeyView,
)

urlpatterns = [
    path("branches", BranchListView.as_view(), name="branches-list"),
    path("branches/<str:branch_id>/meta", BranchMetaView.as_view(), name="branches-meta"),
    path("branding", BrandingView.as_view(), name="branding"),
    path("announcements", AnnouncementListCreateView.as_view(), name="announcements-list"),
    path("announcements/<str:announcement_id>", AnnouncementDeleteView.as_view(), name="announcements-delete"),
    path("notifications/me", MyNotificationsView.as_view(), name="notifications-me"),
    path("notifications/read-all", NotificationReadAllView.as_view(), name="notifications-read-all"),
    path("notifications/vapid-public-key", VapidPublicKeyView.as_view(), name="notifications-vapid-key"),
    path("notifications/status", PushStatusView.as_view(), name="notifications-status"),
    path("notifications/subscribe", PushSubscribeView.as_view(), name="notifications-subscribe"),
    path("notifications/unsubscribe", PushUnsubscribeView.as_view(), name="notifications-unsubscribe"),
    path("notifications/<str:notification_id>/read", NotificationReadView.as_view(), name="notifications-read"),
    path("notifications", NotificationCreateView.as_view(), name="notifications-create"),
    path("calendar", CalendarListCreateView.as_view(), name="calendar-list"),
    path("calendar/<str:event_id>", CalendarDetailView.as_view(), name="calendar-detail"),
    path("audit/logs", AuditLogListView.as_view(), name="audit-logs"),
]
