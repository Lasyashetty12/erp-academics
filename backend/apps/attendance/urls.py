"""Attendance and evening study routes."""
from django.urls import path

from apps.attendance.views import (
    AttendancePhotoSuggestionsView,
    EveningStudyMarkView,
    EveningStudyReportsView,
    EveningStudySessionView,
    FinalizeAttendanceView,
    LectureAttendanceSheetView,
    SaveAttendanceDraftView,
    StudentAttendanceCalendarView,
    StudentAttendanceDayView,
)

urlpatterns = [
    path("attendance/lecture/<str:lecture_session_id>", LectureAttendanceSheetView.as_view()),
    path("attendance/save-draft", SaveAttendanceDraftView.as_view()),
    path("attendance/photo-suggestions", AttendancePhotoSuggestionsView.as_view()),
    path("attendance/finalize", FinalizeAttendanceView.as_view()),
    path("attendance/student/<str:student_id>/calendar", StudentAttendanceCalendarView.as_view()),
    path("attendance/student/<str:student_id>/day", StudentAttendanceDayView.as_view()),
    path("evening-study/session", EveningStudySessionView.as_view()),
    path("evening-study/mark", EveningStudyMarkView.as_view()),
    path("evening-study/reports", EveningStudyReportsView.as_view()),
]
