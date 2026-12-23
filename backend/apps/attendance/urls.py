from django.urls import path

from . import daily_views, leaderboard_views, student_views, views

urlpatterns = [
    path("sessions", views.LectureSessionCreateView.as_view(), name="attendance-session-create"),
    path("sessions/<int:pk>/marks", views.LectureSessionMarkView.as_view(), name="attendance-marks"),
    path("student/<int:student_id>/calendar", student_views.StudentCalendarView.as_view(), name="attendance-student-calendar"),
    path("student/<int:student_id>/day", student_views.StudentDayView.as_view(), name="attendance-student-day"),
    path("me/summary", views.MyAttendanceSummaryView.as_view(), name="attendance-me"),
    path("daily/students/overview", daily_views.StudentDailyOverviewView.as_view(), name="daily-students-overview"),
    path("daily/students", daily_views.StudentDailyListView.as_view(), name="daily-students-list"),
    path("daily/students/leaderboard", leaderboard_views.StudentLeaderboardView.as_view(), name="daily-students-leaderboard"),
    path("daily/students/mark", daily_views.StudentDailyMarkView.as_view(), name="daily-students-mark"),
    path("daily/staff/overview", daily_views.StaffDailyOverviewView.as_view(), name="daily-staff-overview"),
    path("daily/staff", daily_views.StaffDailyListView.as_view(), name="daily-staff-list"),
    path("daily/staff/mark", daily_views.StaffDailyMarkView.as_view(), name="daily-staff-mark"),
]
