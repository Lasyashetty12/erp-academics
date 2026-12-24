"""Routes of the campus modules, mounted once at /api/ in config/urls.py."""

from django.urls import path

from . import views_blueprint, views_comms, views_fee, views_hostel, views_issues, views_notifications, views_workspace

urlpatterns = [
    # shared data for the in-browser screens, hostel beds and gate passes
    path("workspace/academics", views_workspace.WorkspaceAcademicsView.as_view(), name="workspace-academics"),
    path("notifications/me", views_notifications.MyNotificationsView.as_view(), name="notifications-me"),
    path("notifications/read-all", views_notifications.ReadAllView.as_view(), name="notifications-read-all"),
    path("notifications/<int:pk>/read", views_notifications.ReadView.as_view(), name="notification-read"),
    path("hostel/hierarchy", views_hostel.HierarchyView.as_view(), name="hostel-hierarchy"),
    path("hostel/rooms", views_hostel.RoomCreateView.as_view(), name="hostel-rooms"),
    path("hostel/unallocated-students", views_hostel.UnallocatedView.as_view(), name="hostel-unallocated"),
    path("hostel/requests/<int:pk>/approve", views_hostel.RequestApproveView.as_view(), name="hostel-request-approve"),
    path("hostel/requests/<int:pk>/reject", views_hostel.RequestRejectView.as_view(), name="hostel-request-reject"),
    path("hostel/beds/<int:pk>/allocate", views_hostel.BedAllocateView.as_view(), name="hostel-bed-allocate"),
    path("hostel/beds/<int:pk>/vacate", views_hostel.BedVacateView.as_view(), name="hostel-bed-vacate"),
    path("hostel/placements", views_workspace.HostelPlacementsView.as_view(), name="hostel-placements"),
    path("gate-pass/outpasses", views_workspace.OutpassListView.as_view(), name="gate-pass-outpasses"),
    path("gate-pass/outpasses/<str:number>/otp", views_workspace.OutpassOtpView.as_view(), name="gate-pass-otp"),
    path("gate-pass/outpasses/<str:number>/otp/cancel", views_workspace.OutpassOtpCancelView.as_view(), name="gate-pass-otp-cancel"),
    path("gate-pass/outpasses/<str:number>/release", views_workspace.OutpassReleaseView.as_view(), name="gate-pass-release"),
    path("gate-pass/my-codes", views_workspace.MyCodesView.as_view(), name="gate-pass-my-codes"),
    path("gate-pass/my-children", views_workspace.MyChildrenView.as_view(), name="gate-pass-my-children"),
    path("hostel/students/<int:student_id>/parent", views_workspace.LinkParentView.as_view(), name="hostel-link-parent"),
    # Blueprint
    path("blueprint/campuses", views_blueprint.CampusListView.as_view(), name="blueprint-campuses"),
    path("blueprint/campuses/<int:pk>", views_blueprint.CampusDetailView.as_view(), name="blueprint-campus"),
    path("blueprint/rooms/<int:room_id>", views_blueprint.RoomBenchesView.as_view(), name="blueprint-room-benches"),
    # Notice board, calendar, SMS
    path("announcements", views_comms.AnnouncementListView.as_view(), name="announcements"),
    path("announcements/<int:pk>", views_comms.AnnouncementDetailView.as_view(), name="announcement"),
    path("calendar", views_comms.CalendarListView.as_view(), name="calendar"),
    path("calendar/<int:pk>", views_comms.CalendarDetailView.as_view(), name="calendar-event"),
    path("sms/workflows", views_comms.SmsWorkflowListView.as_view(), name="sms-workflows"),
    path("sms/workflows/<str:key>", views_comms.SmsWorkflowDetailView.as_view(), name="sms-workflow"),
    path("sms/logs", views_comms.SmsLogListView.as_view(), name="sms-logs"),
    path("sms/send", views_comms.SmsSendView.as_view(), name="sms-send"),
    # Reported issues
    path("floor-issues", views_issues.IssueListView.as_view(), name="floor-issues"),
    path("floor-issues/recipients", views_issues.IssueRecipientsView.as_view(), name="floor-issue-recipients"),
    path("floor-issues/<int:pk>", views_issues.IssueDetailView.as_view(), name="floor-issue"),
    path("floor-issues/<int:pk>/forward", views_issues.IssueForwardView.as_view(), name="floor-issue-forward"),
    # Fee
    path("fee/options", views_fee.FeeOptionsView.as_view(), name="fee-options"),
    path("fee/heads", views_fee.FeeHeadListView.as_view(), name="fee-heads"),
    path("fee/heads/<int:pk>", views_fee.FeeHeadDetailView.as_view(), name="fee-head"),
    path("fee/students", views_fee.FeeStudentListView.as_view(), name="fee-students"),
    path("fee/students/<int:pk>", views_fee.FeeSummaryView.as_view(), name="fee-student"),
    path("fee/me", views_fee.FeeSummaryView.as_view(), name="fee-me"),
    path("fee/payments", views_fee.FeePaymentListView.as_view(), name="fee-payments"),
]
