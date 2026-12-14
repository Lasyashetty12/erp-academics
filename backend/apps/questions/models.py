"""Questions added in the ERP. Existing questions stay in the college bank and are read-only (stage 2)."""

from django.conf import settings
from django.db import models

from apps.academics.models import Subject


class QuestionType(models.TextChoices):
    MCQ_SINGLE = "MCQ_SINGLE", "MCQ (single correct)"
    MCQ_MULTI = "MCQ_MULTI", "MCQ (one or more correct)"
    NUMERICAL = "NUMERICAL", "Numerical"
    SUBJECTIVE = "SUBJECTIVE", "Subjective"


class Question(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="erp_questions")
    chapter = models.CharField(max_length=200)
    topic = models.CharField(max_length=200, blank=True)
    level = models.CharField(max_length=50, blank=True)
    track = models.CharField(max_length=50, blank=True)
    test_question_no = models.CharField(max_length=50, blank=True)
    qtype = models.CharField(max_length=20, choices=QuestionType.choices, default=QuestionType.MCQ_SINGLE)
    text = models.TextField()
    image = models.FileField(upload_to="questions/", blank=True)
    # [{"text": "...", "image": "<storage path or empty>"}, ...]
    options = models.JSONField(default=list, blank=True)
    # indexes into options, e.g. [0] or [1, 3]
    answers = models.JSONField(default=list, blank=True)
    numeric_answer = models.CharField(max_length=100, blank=True)
    solution = models.TextField(blank=True)
    solution_image = models.FileField(upload_to="questions/solutions/", blank=True)
    table_latex = models.TextField(blank=True)
    keep_option_order = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="erp_questions"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-id"]
        indexes = [models.Index(fields=["subject", "chapter"], name="questions_subj_chap_idx")]

    def __str__(self) -> str:
        return f"{self.subject} / {self.chapter}: {self.text[:60]}"


class StoredPaper(models.Model):
    """A question paper built in the Papers screens. `data` holds the whole paper, including a copy of every question
    chosen (so the paper still prints the same if the bank changes later)."""

    name = models.CharField(max_length=200, blank=True)
    data = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="stored_papers"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return self.name or f"Paper {self.pk}"


class StoredTest(models.Model):
    """A test built in the Tests screens. `data` holds the whole test, including the questions it uses (copied)."""

    name = models.CharField(max_length=200, blank=True)
    data = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="stored_tests"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return self.name or f"Test {self.pk}"
