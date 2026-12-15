from rest_framework import serializers

from .models import User


class UserSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    avatar_url = serializers.SerializerMethodField()

    def get_avatar_url(self, user):
        """The real uploaded photo (profile photo first, then the user's own); empty if none."""
        for name in ("teacher_profile", "student_profile"):
            profile = getattr(user, name, None)
            if profile is not None and getattr(profile, "photo_url", ""):
                return profile.photo_url
        return user.avatar_url or ""

    class Meta:
        model = User
        fields = ["id", "username", "full_name", "email", "role", "avatar_url"]
        read_only_fields = fields


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(max_length=128, write_only=True)
