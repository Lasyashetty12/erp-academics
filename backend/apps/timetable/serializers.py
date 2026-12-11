from rest_framework import serializers

from .models import TimetableEntry


class TimetableEntrySerializer(serializers.ModelSerializer):
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    teacher_name = serializers.CharField(source="teacher.user.full_name", read_only=True)
    room_name = serializers.CharField(source="room.name", read_only=True)

    class Meta:
        model = TimetableEntry
        fields = [
            "id",
            "school_class",
            "subject",
            "subject_name",
            "teacher",
            "teacher_name",
            "room",
            "room_name",
            "day_of_week",
            "period_number",
        ]
        read_only_fields = fields


class GenerateTimetableSerializer(serializers.Serializer):
    school_class = serializers.IntegerField(required=False, allow_null=True)
