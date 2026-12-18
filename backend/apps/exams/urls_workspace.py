"""Exam workspace routes, mounted once at /api/ in config/urls.py."""

from django.urls import path

from . import views_workspace as v

urlpatterns = [
    path("exam-workspace/state", v.StateView.as_view(), name="exam-ws-state"),
    path("exam-workspace/plan", v.PlanView.as_view(), name="exam-ws-plan"),
    path("exam-workspace/requests", v.RequestsView.as_view(), name="exam-ws-requests"),
    path("exam-workspace/requests/<int:pk>/assign", v.AssignView.as_view(), name="exam-ws-assign"),
    path("exam-workspace/notes", v.NotesView.as_view(), name="exam-ws-notes"),
    path("exam-workspace/notes/read", v.NotesReadView.as_view(), name="exam-ws-notes-read"),
    path("exam-management/my-duties", v.MyDutiesView.as_view(), name="exam-my-duties"),
    path("exam-management/duties/<int:pk>/qr-token", v.DutyQrView.as_view(), name="exam-duty-qr"),
    path("exam-management/invigilation-scan", v.ScanView.as_view(), name="exam-scan"),
    path("exam-management/sessions/<int:pk>/seating", v.SessionSeatingView.as_view(), name="exam-session-seating"),
    path("exam-management/sessions/<int:pk>/attendance", v.SessionAttendanceView.as_view(), name="exam-session-attendance"),
    path("exam-management/sessions/<int:pk>/attendance/bulk", v.SessionAttendanceBulkView.as_view(), name="exam-session-attendance-bulk"),
    path("exam-management/my-seating", v.MySeatingView.as_view(), name="exam-my-seating"),
    path("exam-management/child-seating", v.ChildSeatingView.as_view(), name="exam-child-seating"),
]
