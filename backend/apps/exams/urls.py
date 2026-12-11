from django.urls import path

from . import views

urlpatterns = [
    path("", views.ExamListCreateView.as_view(), name="exam-list"),
    path("subjects", views.ExamSubjectListCreateView.as_view(), name="exam-subject-list"),
    path("subjects/<int:pk>/marks", views.EnterMarksView.as_view(), name="exam-marks"),
    path("<int:pk>/seating", views.ExamSeatingView.as_view(), name="exam-seating"),
]
