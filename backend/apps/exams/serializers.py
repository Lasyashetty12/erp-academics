from rest_framework import serializers

from apps.academics.models import StudentProfile

from .models import Exam, ExamSeat, ExamSubject, StudentMark


class ExamSerializer(serializers.ModelSerializer):
    class Meta:
        model = Exam
        fields = ["id", "name", "exam_type", "academic_year", "start_date", "end_date"]


class ExamSubjectSerializer(serializers.ModelSerializer):
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    subject_code = serializers.CharField(source="subject.code", read_only=True)
    school_class = serializers.IntegerField(source="subject.school_class_id", read_only=True)

    class Meta:
        model = ExamSubject
        fields = [
            "id",
            "exam",
            "subject",
            "subject_name",
            "subject_code",
            "school_class",
            "max_marks",
            "passing_marks",
            "exam_date",
        ]
        read_only_fields = ["subject_name", "subject_code", "school_class"]

    def validate(self, attrs):
        if attrs["passing_marks"] > attrs["max_marks"]:
            raise serializers.ValidationError("Passing marks cannot exceed max marks.")
        return attrs


class MarkItemSerializer(serializers.Serializer):
    student = serializers.IntegerField()
    marks = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=0, required=False, allow_null=True)
    is_absent = serializers.BooleanField(default=False)


class EnterMarksSerializer(serializers.Serializer):
    marks = MarkItemSerializer(many=True, allow_empty=False)

    def validate(self, attrs):
        exam_subject = self.context["exam_subject"]
        ids = [m["student"] for m in attrs["marks"]]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("A student appears more than once.")
        valid = set(
            StudentProfile.objects.filter(
                id__in=ids, school_class=exam_subject.subject.school_class
            ).values_list("id", flat=True)
        )
        outside = [i for i in ids if i not in valid]
        if outside:
            raise serializers.ValidationError(f"Students not in this class: {outside}")
        for item in attrs["marks"]:
            if not item["is_absent"] and item.get("marks") is not None and item["marks"] > exam_subject.max_marks:
                raise serializers.ValidationError(
                    f"Marks for student {item['student']} exceed the maximum of {exam_subject.max_marks}."
                )
        return attrs


class StudentMarkSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.user.full_name", read_only=True)

    class Meta:
        model = StudentMark
        fields = ["id", "student", "student_name", "marks", "is_absent"]


class ExamSeatSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.user.full_name", read_only=True)
    room_name = serializers.CharField(source="room.name", read_only=True)

    class Meta:
        model = ExamSeat
        fields = ["id", "student", "student_name", "room", "room_name", "seat_number"]
