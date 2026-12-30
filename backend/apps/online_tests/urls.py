"""Mounted at /api/online-tests/ in config/urls.py."""

from django.urls import path

from apps.online_tests import views as v
from apps.online_tests import views_omr as o
from apps.online_tests import views_reports as r

urlpatterns = [
    path("reports/", r.TestReportsView.as_view(), name="online-test-reports"),
    path("student/<int:student_id>/analysis/", r.StudentAnalysisView.as_view(), name="online-test-student-analysis"),
    path("omr/blank/<str:exam>/", o.OmrBlankSheetView.as_view(), name="online-test-omr-blank"),
    path("<int:test_id>/omr/", o.OmrSheetsView.as_view(), name="online-test-omr"),
    path("<int:test_id>/omr/<int:sheet_id>/", o.OmrSheetDetailView.as_view(), name="online-test-omr-sheet"),
    path("", v.TestListCreateView.as_view(), name="online-tests"),
    path("<int:test_id>/", v.TestDetailView.as_view(), name="online-test-detail"),
    path("<int:test_id>/paper/", v.TestPaperUploadView.as_view(), name="online-test-paper"),
    path("<int:test_id>/questions/", v.TestQuestionCreateView.as_view(), name="online-test-questions"),
    path("questions/<int:question_id>/", v.TestQuestionDetailView.as_view(), name="online-test-question-detail"),
    path("<int:test_id>/submit/", v.TestSubmitView.as_view(), name="online-test-submit"),
    path("<int:test_id>/marks/", r.TestMarksView.as_view(), name="online-test-marks"),
    path("<int:test_id>/results/", v.TestResultsView.as_view(), name="online-test-results"),
    path("<int:test_id>/my-analysis/", v.TestMyAnalysisView.as_view(), name="online-test-my-analysis"),
    path("<int:test_id>/my-submission/", v.TestMySubmissionView.as_view(), name="online-test-my-submission"),
]
