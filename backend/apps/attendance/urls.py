from django.urls import path

from . import views

urlpatterns = [
    path("sessions", views.LectureSessionCreateView.as_view(), name="attendance-session-create"),
    path("sessions/<int:pk>/marks", views.LectureSessionMarkView.as_view(), name="attendance-marks"),
    path("me/summary", views.MyAttendanceSummaryView.as_view(), name="attendance-me"),
]
