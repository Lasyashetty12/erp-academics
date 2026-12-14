from rest_framework import serializers

from .models import Question, QuestionType, StoredPaper, StoredTest


class QuestionSerializer(serializers.ModelSerializer):
    subject_name = serializers.CharField(source="subject.name", read_only=True)

    class Meta:
        model = Question
        fields = [
            "id", "subject", "subject_name", "chapter", "topic", "level", "track", "test_question_no",
            "qtype", "text", "image", "options", "answers", "numeric_answer", "solution", "solution_image",
            "table_latex", "keep_option_order", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, data):
        inst = self.instance
        qtype = data.get("qtype", inst.qtype if inst else QuestionType.MCQ_SINGLE)
        options = data.get("options", inst.options if inst else [])
        answers = data.get("answers", inst.answers if inst else [])

        if qtype in (QuestionType.MCQ_SINGLE, QuestionType.MCQ_MULTI):
            if len(options) < 2:
                raise serializers.ValidationError({"options": "Add at least two options."})
            if not answers:
                raise serializers.ValidationError({"answers": "Mark the correct option."})
            if any(not isinstance(i, int) or i < 0 or i >= len(options) for i in answers):
                raise serializers.ValidationError({"answers": "Answer must point to an existing option."})
            if qtype == QuestionType.MCQ_SINGLE and len(answers) != 1:
                raise serializers.ValidationError({"answers": "A single-correct MCQ needs exactly one answer."})
        return data


class _StoredSerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()
    is_owner = serializers.SerializerMethodField()

    def get_created_by_name(self, obj):
        u = obj.created_by
        return (u.get_full_name() or u.username) if u else ""

    def get_is_owner(self, obj):
        req = self.context.get("request")
        return bool(req and obj.created_by_id == req.user.id)

    def validate_data(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Send the paper or test as an object.")
        return value


class StoredPaperSerializer(_StoredSerializer):
    class Meta:
        model = StoredPaper
        fields = ["id", "name", "data", "created_by_name", "is_owner", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class StoredTestSerializer(_StoredSerializer):
    class Meta:
        model = StoredTest
        fields = ["id", "name", "data", "created_by_name", "is_owner", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]
