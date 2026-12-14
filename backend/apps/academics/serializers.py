from rest_framework import serializers

from .models import Room, SchoolClass, StudentProfile, Subject, TeacherProfile


class SchoolClassSerializer(serializers.ModelSerializer):
    student_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = SchoolClass
        fields = ["id", "name", "code", "academic_year", "standard", "stream", "section", "student_count"]


class RoomSerializer(serializers.ModelSerializer):
    class Meta:
        model = Room
        fields = ["id", "name", "capacity"]


class SubjectSerializer(serializers.ModelSerializer):
    teacher_name = serializers.SerializerMethodField()

    class Meta:
        model = Subject
        fields = ["id", "school_class", "name", "code", "weekly_periods", "teacher", "teacher2", "teacher_name"]

    def get_teacher_name(self, obj):
        return obj.teacher.user.full_name if obj.teacher_id else ""


class StudentSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = StudentProfile
        fields = ["id", "username", "full_name", "school_class", "roll_number"]


class TeacherSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name", read_only=True)

    class Meta:
        model = TeacherProfile
        fields = ["id", "employee_code", "full_name", "department", "staff_type"]
