"""Routes for the Staffs screen. Mounted at /api/, so the paths are /api/teachers/... and /api/staff/...."""

from django.urls import path

from . import views_people as v

urlpatterns = [
    path("teachers/departments", v.TeacherDepartmentsView.as_view(), name="teacher-departments"),
    path("teachers/designations", v.TeacherDesignationsView.as_view(), name="teacher-designations"),
    path("teachers", v.TeacherListCreateView.as_view(), name="teachers"),
    path("teachers/<int:pk>", v.TeacherDetailView.as_view(), name="teacher-detail"),
    path("teachers/<int:pk>/photo", v.PersonPhotoView.as_view(kind="teacher"), name="teacher-photo"),
    path("staff/categories", v.StaffCategoriesView.as_view(), name="staff-categories"),
    path("staff", v.StaffListCreateView.as_view(), name="staff"),
    path("staff/<int:pk>", v.StaffDetailView.as_view(), name="staff-detail"),
    path("staff/<int:pk>/photo", v.PersonPhotoView.as_view(kind="staff"), name="staff-photo"),
    path("staff/<int:pk>/attendance", v.StaffAttendanceMarkView.as_view(), name="staff-attendance"),
]
