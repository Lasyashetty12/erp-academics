from django.core.files.storage import default_storage
from django.shortcuts import get_object_or_404
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Question
from .serializers import QuestionSerializer
from .views import QUESTION_STAFF


class QuestionImagesView(APIView):
    """POST multipart to /api/questions/<id>/images/ with question_image, solution_image and option_image_<n>
    (n = position in the saved options). Files go to file storage (R2 in the ERP)."""

    permission_classes = [IsAuthenticated, QUESTION_STAFF]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, pk):
        q = get_object_or_404(Question, pk=pk)
        if "question_image" in request.FILES:
            f = request.FILES["question_image"]
            q.image = default_storage.save(f"questions/{q.pk}/stem/{f.name}", f)
        if "solution_image" in request.FILES:
            f = request.FILES["solution_image"]
            q.solution_image = default_storage.save(f"questions/{q.pk}/solution/{f.name}", f)
        opts = list(q.options or [])
        for i in range(len(opts)):
            key = f"option_image_{i}"
            if key in request.FILES:
                f = request.FILES[key]
                opts[i] = {**opts[i], "image": default_storage.save(f"questions/{q.pk}/option{i + 1}/{f.name}", f)}
        q.options = opts
        q.save()
        return Response(QuestionSerializer(q).data)
