"""Custom RBAC user model and Web Push subscription storage."""
from __future__ import annotations

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone

from apps.common.models import StringIdModel, TimestampedModel


class UserRole(models.TextChoices):
    ADMIN = "ADMIN", "Admin"
    PRINCIPAL = "PRINCIPAL", "Principal"
    HOD = "HOD", "HOD"
    TEACHER = "TEACHER", "Teacher"
    FLOOR_ATTENDER = "FLOOR_ATTENDER", "Floor Attender"
    NON_TEACHING_STAFF = "NON_TEACHING_STAFF", "Non-Teaching Staff"
    GATE_STAFF = "GATE_STAFF", "Gate Staff"
    WARDEN = "WARDEN", "Warden"
    HEAD_WARDEN = "HEAD_WARDEN", "Head Warden"
    STUDENT = "STUDENT", "Student"
    PARENT = "PARENT", "Parent"
    EXAM_DEPARTMENT = "EXAM_DEPARTMENT", "Exam Department"


class UserManager(BaseUserManager):
    """Manager preserving custom string IDs and secure password hashing."""

    def create_user(self, username: str, password: str | None = None, **extra_fields):
        if not username:
            raise ValueError("Username is required.")
        username = username.strip().lower()
        extra_fields.setdefault("role", UserRole.STUDENT)
        extra_fields.setdefault("name", username)
        user = self.model(username=username, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, username: str, password: str, **extra_fields):
        extra_fields.setdefault("role", UserRole.ADMIN)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        return self.create_user(username=username, password=password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin, StringIdModel):
    """Campus ERP user mapped cleanly to the `users` table."""

    password = models.CharField(max_length=255, db_column="password_hash")
    branch = models.ForeignKey(
        "core.Branch",
        on_delete=models.CASCADE,
        related_name="users",
        db_column="branch_id",
        null=True,
        blank=True,
    )
    username = models.CharField(max_length=128, unique=True)
    role = models.CharField(max_length=32, choices=UserRole.choices, default=UserRole.STUDENT, db_index=True)
    name = models.CharField(max_length=128)
    email = models.CharField(max_length=128, null=True, blank=True, db_index=True)
    phone = models.CharField(max_length=64, null=True, blank=True)
    avatar_url = models.TextField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    staff_category = models.CharField(max_length=64, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["name", "role"]

    class Meta:
        db_table = "users"
        indexes = [
            models.Index(fields=["branch", "role"], name="idx_users_branch_role"),
        ]

    def __str__(self) -> str:
        return f"{self.username} ({self.role})"


class PushSubscription(TimestampedModel):
    """Web Push VAPID subscription per browser/device."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="push_subscriptions", db_column="user_id")
    endpoint = models.TextField(unique=True)
    p256dh = models.CharField(max_length=255)
    auth = models.CharField(max_length=255)
    user_agent = models.TextField(null=True, blank=True)
    platform = models.CharField(max_length=64, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "push_subscriptions"
        indexes = [
            models.Index(fields=["user"], name="idx_push_subscriptions_user"),
        ]
