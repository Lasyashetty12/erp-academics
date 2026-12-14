from django.urls import path
from apps.exams.report_cumulative import CumulativeReportView, MyCumulativeReportView, StudentSearchView, StudentLookupView
from apps.exams.leaderboard_views import ExamLeaderboardView

from . import views

urlpatterns = [
    path("", views.ExamListCreateView.as_view(), name="exam-list"),
    path("reports/cumulative", CumulativeReportView.as_view(), name="report-cumulative"),
    path("subjects", views.ExamSubjectListCreateView.as_view(), name="exam-subject-list"),
    path("subjects/<int:pk>/marks", views.EnterMarksView.as_view(), name="exam-marks"),
    path("leaderboard", ExamLeaderboardView.as_view(), name="exam-leaderboard"),
    path("<int:pk>/seating", views.ExamSeatingView.as_view(), name="exam-seating"),
    path("reports/me", MyCumulativeReportView.as_view(), name="report-me"),
    path("reports/lookup", StudentLookupView.as_view(), name="report-lookup"),
]