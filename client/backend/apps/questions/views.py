from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from apps.accounts.models import Role
from apps.common.permissions import roles

from .models import Question
from .serializers import QuestionSerializer

# Staff who can read and write ERP questions. Students and parents get no access.
QUESTION_STAFF = roles(Role.ADMIN, Role.PRINCIPAL, Role.TEACHER)


class QuestionListCreateView(generics.ListCreateAPIView):
    serializer_class = QuestionSerializer
    permission_classes = [IsAuthenticated, QUESTION_STAFF]

    def get_queryset(self):
        qs = Question.objects.select_related("subject")
        p = self.request.query_params
        if p.get("subject"):
            qs = qs.filter(subject_id=p["subject"])
        if p.get("chapter"):
            qs = qs.filter(chapter=p["chapter"])
        if p.get("topic"):
            qs = qs.filter(topic=p["topic"])
        return qs

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class QuestionDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = QuestionSerializer
    permission_classes = [IsAuthenticated, QUESTION_STAFF]
    queryset = Question.objects.select_related("subject")
