from django.contrib.auth.models import AbstractUser
from django.db import models


class Role(models.TextChoices):
    # The full role list is in the Manchester schema; add the rest as their screens are ported.
    ADMIN = "ADMIN", "Admin"
    PRINCIPAL = "PRINCIPAL", "Principal"
    TEACHER = "TEACHER", "Teacher"
    STUDENT = "STUDENT", "Student"
    PARENT = "PARENT", "Parent"
    HOD = "HOD", "Head of department"
    STAFF = "STAFF", "Non-teaching staff"
    # Roles of the exam and campus screens (Chandrakala's modules).
    EXAM_DEPARTMENT = "EXAM_DEPARTMENT", "Exam department"
    WARDEN = "WARDEN", "Hostel warden"
    HEAD_WARDEN = "HEAD_WARDEN", "Head warden"
    FLOOR_ATTENDER = "FLOOR_ATTENDER", "Floor attender"
    GATE_STAFF = "GATE_STAFF", "Gate security"


class User(AbstractUser):
    role = models.CharField(max_length=32, choices=Role.choices, default=Role.STUDENT)
    phone = models.CharField(max_length=64, blank=True)
    avatar_url = models.CharField(max_length=500, blank=True)

    @property
    def full_name(self):
        return self.get_full_name() or self.username
