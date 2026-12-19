from django.urls import path

from . import views, views_leave

urlpatterns = [
    path("leave-requests", views_leave.LeaveRequestsView.as_view(), name="leave-requests"),
    path("leave-requests/<int:pk>", views_leave.LeaveRequestDetailView.as_view(), name="leave-request-detail"),
    path("leave-requests/<int:pk>/available", views_leave.LeaveAvailableView.as_view(), name="leave-request-available"),
    path("leave-requests/<int:pk>/decide", views_leave.LeaveDecideView.as_view(), name="leave-request-decide"),
    path("substitutions", views_leave.SubstitutionsView.as_view(), name="substitutions"),
    path("", views.TimetableListView.as_view(), name="timetable-list"),
    path("generate", views.GenerateTimetableView.as_view(), name="timetable-generate"),
    path("periods", views.PeriodListView.as_view(), name="timetable-periods"),
    path("workload", views.WorkloadView.as_view(), name="timetable-workload"),
    path("sections", views.SectionTimetableView.as_view(), name="timetable-sections"),
    path("versions", views.VersionListView.as_view(), name="timetable-versions"),
    path("publish", views.PublishTimetableView.as_view(), name="timetable-publish"),
    path("versions/<int:pk>/entries", views.VersionEntriesView.as_view(), name="timetable-version-entries"),
    path("versions/<int:pk>/grid", views.VersionGridView.as_view(), name="timetable-version-grid"),
    path("versions/<int:pk>/<str:action>", views.VersionActionView.as_view(), name="timetable-version-action"),
]
