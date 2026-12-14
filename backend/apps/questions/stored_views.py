from rest_framework import generics
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated

from .models import StoredPaper, StoredTest
from .serializers import StoredPaperSerializer, StoredTestSerializer
from .views import QUESTION_STAFF


class _OwnerRule:
    """All staff can list and view. Only the creator can change or delete."""

    permission_classes = [IsAuthenticated, QUESTION_STAFF]

    def _check_owner(self, obj):
        if obj.created_by_id != self.request.user.id:
            raise PermissionDenied("Only the person who made this can change or delete it.")

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    def perform_update(self, serializer):
        self._check_owner(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self._check_owner(instance)
        instance.delete()


class PaperListCreateView(_OwnerRule, generics.ListCreateAPIView):
    serializer_class = StoredPaperSerializer
    queryset = StoredPaper.objects.select_related("created_by")


class PaperDetailView(_OwnerRule, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = StoredPaperSerializer
    queryset = StoredPaper.objects.select_related("created_by")


class TestListCreateView(_OwnerRule, generics.ListCreateAPIView):
    serializer_class = StoredTestSerializer
    queryset = StoredTest.objects.select_related("created_by")


class TestDetailView(_OwnerRule, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = StoredTestSerializer
    queryset = StoredTest.objects.select_related("created_by")
