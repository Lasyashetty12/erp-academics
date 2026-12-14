from django.urls import path

from . import views

urlpatterns = [
    path("classes", views.ClassListView.as_view(), name="class-list"),
    path("rooms", views.RoomListView.as_view(), name="room-list"),
    path("subjects", views.SubjectListView.as_view(), name="subject-list"),
    path("students", views.StudentListView.as_view(), name="student-list"),
    path("teachers", views.TeacherListView.as_view(), name="teacher-list"),
    path("section-plan", views.SectionPlanView.as_view(), name="section-plan"),
]
