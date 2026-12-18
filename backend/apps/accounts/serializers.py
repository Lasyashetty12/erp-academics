"""OpenAPI-typed serializers for cookie/mobile JWT authentication."""
from rest_framework import serializers

from apps.accounts.models import User


class LoginRequestSerializer(serializers.Serializer):
    """Accepts email, username, or identifier alongside password."""

    email = serializers.CharField(required=False, allow_blank=True)
    username = serializers.CharField(required=False, allow_blank=True)
    identifier = serializers.CharField(required=False, allow_blank=True)
    password = serializers.CharField(write_only=True)


class AuthUserSerializer(serializers.ModelSerializer):
    """Canonical ERP user profile returned by /auth/login and /auth/me."""

    branch_name = serializers.CharField(source="branch.name", read_only=True, default=None)
    branch_code = serializers.CharField(source="branch.code", read_only=True, default=None)
    branch_city = serializers.CharField(source="branch.city", read_only=True, default=None)
    teacher_id = serializers.SerializerMethodField()
    student_id = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "role",
            "name",
            "email",
            "phone",
            "branch_id",
            "branch_name",
            "branch_code",
            "branch_city",
            "avatar_url",
            "staff_category",
            "teacher_id",
            "student_id",
        )

    def get_teacher_id(self, obj: User) -> str | None:
        tp = getattr(obj, "teacher_profile", None)
        return tp.id if tp else None

    def get_student_id(self, obj: User) -> str | None:
        if obj.role == "STUDENT":
            sp = getattr(obj, "student_profile", None)
            return sp.id if sp else None
        return None


class LoginResponseSerializer(serializers.Serializer):
    """Response schema for login (httpOnly cookies set for web; optional token for Expo mobile)."""

    user = AuthUserSerializer()
    csrfToken = serializers.CharField()
    token = serializers.CharField(required=False)
    refresh = serializers.CharField(required=False)


class CsrfTokenResponseSerializer(serializers.Serializer):
    """CSRF bootstrap payload."""

    csrfToken = serializers.CharField()
