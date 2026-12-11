from django.urls import path

from . import views

urlpatterns = [
    path("", views.TimetableListView.as_view(), name="timetable-list"),
    path("generate", views.GenerateTimetableView.as_view(), name="timetable-generate"),
]
