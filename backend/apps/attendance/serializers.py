from rest_framework import serializers

from apps.academics.models import StudentProfile

from .models import AttendanceRecord, AttendanceStatus, LectureSession


class LectureSessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = LectureSession
        fields = ["id", "school_class", "subject", "teacher", "date", "period_number"]
        read_only_fields = ["id", "teacher"]
        # The database constraint is the single source of truth, so a clash returns 409 (see the view).
        validators = []


class MarkItemSerializer(serializers.Serializer):
    student = serializers.IntegerField()
    status = serializers.ChoiceField(choices=AttendanceStatus.choices)


class MarkAttendanceSerializer(serializers.Serializer):
    marks = MarkItemSerializer(many=True, allow_empty=False)

    def validate(self, attrs):
        session = self.context["session"]
        ids = [m["student"] for m in attrs["marks"]]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("A student appears more than once.")
        valid = set(
            StudentProfile.objects.filter(id__in=ids, school_class=session.school_class).values_list(
                "id", flat=True
            )
        )
        outside = [i for i in ids if i not in valid]
        if outside:
            raise serializers.ValidationError(f"Students not in this class: {outside}")
        return attrs


class AttendanceRecordSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.user.full_name", read_only=True)

    class Meta:
        model = AttendanceRecord
        fields = ["id", "student", "student_name", "status"]
