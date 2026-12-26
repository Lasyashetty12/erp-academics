"""Routes for the Staffs screen. Mounted at /api/, so the paths are /api/teachers/... and /api/staff/...."""

from django.urls import path

from . import views_admissions as ad
from . import views_batches as bt
from . import views_people as v
from . import views_students as st

urlpatterns = [
    path("teachers/departments", v.TeacherDepartmentsView.as_view(), name="teacher-departments"),
    path("teachers/designations", v.TeacherDesignationsView.as_view(), name="teacher-designations"),
    path("teachers", v.TeacherListCreateView.as_view(), name="teachers"),
    path("teachers/me/profile", st.TeacherMeProfileView.as_view(), name="teacher-me-profile"),
    path("teachers/me/timetable", st.TeacherMeTimetableView.as_view(), name="teacher-me-timetable"),
    path("teachers/<int:pk>", v.TeacherDetailView.as_view(), name="teacher-detail"),
    path("people/me", v.MyProfileView.as_view(), name="my-profile"),
    path("people/me/photo", v.MyPhotoView.as_view(), name="my-photo"),
    path("teachers/<int:pk>/photo", v.PersonPhotoView.as_view(kind="teacher"), name="teacher-photo"),
    path("teachers/<int:pk>/password", v.TeacherPasswordView.as_view(), name="teacher-password"),
    path("staff/categories", v.StaffCategoriesView.as_view(), name="staff-categories"),
    path("staff", v.StaffListCreateView.as_view(), name="staff"),
    path("staff/<int:pk>", v.StaffDetailView.as_view(), name="staff-detail"),
    path("staff/<int:pk>/photo", v.PersonPhotoView.as_view(kind="staff"), name="staff-photo"),
    path("staff/<int:pk>/attendance", v.StaffAttendanceMarkView.as_view(), name="staff-attendance"),
    path("classes", st.ClassListView.as_view(), name="classes"),
    path("classes/rooms", st.RoomListView.as_view(), name="class-rooms"),
    path("classes/class-teacher-options", st.ClassTeacherOptionsView.as_view(), name="class-teacher-options"),
    path("classes/sections/<int:pk>/class-teacher", st.SectionClassTeacherView.as_view(), name="section-class-teacher"),
    path("classes/<str:standard>/sections", st.SectionCreateView.as_view(), name="section-create"),
    path("timetable-generator/all-classes", st.AllClassesTimetableView.as_view(), name="all-classes-timetable"),
    path("students/options/classes-batches", st.ClassBatchOptionsView.as_view(), name="student-options"),
    path("students", st.StudentListCreateView.as_view(), name="students"),
    path("students/<int:pk>", st.StudentDetailView.as_view(), name="student-detail"),
    path("students/<int:pk>/marks/<str:category>", st.StudentMarksView.as_view(), name="student-marks"),
    path("students/<int:pk>/photo", st.StudentPhotoView.as_view(), name="student-photo"),
    path("students/<int:pk>/password", st.StudentPasswordView.as_view(), name="student-password"),
    path("admissions", ad.AdmissionListCreateView.as_view(), name="admissions"),
    path("admissions/<int:pk>", ad.AdmissionDetailView.as_view(), name="admission-detail"),
    path("admissions/<int:pk>/admit", ad.AdmissionAdmitView.as_view(), name="admission-admit"),
    path("batches/name-presets", bt.BatchPresetsView.as_view(), name="batch-presets"),
    path("batches", bt.BatchListCreateView.as_view(), name="batches"),
    path("batches/<int:pk>", bt.BatchDetailView.as_view(), name="batch-detail"),
]
