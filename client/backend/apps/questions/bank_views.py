from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import bank
from .views import QUESTION_STAFF


class BankSyllabusView(APIView):
    """GET /api/questions/bank/syllabus/?subject=Physics -> chapters and counts from the college banks."""

    permission_classes = [IsAuthenticated, QUESTION_STAFF]

    def get(self, request):
        subject = request.query_params.get("subject", "")
        try:
            return Response(bank.syllabus(subject))
        except LookupError as e:
            return Response({"detail": str(e)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except Exception:
            return Response({"detail": "The college question bank could not be reached."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)


class BankChapterQuestionsView(APIView):
    """GET /api/questions/bank/questions/?bank=PHY_11&chapter=General (read-only)."""

    permission_classes = [IsAuthenticated, QUESTION_STAFF]

    def get(self, request):
        key = request.query_params.get("bank", "")
        chapter = request.query_params.get("chapter", "")
        if key not in bank.BANKS or not chapter:
            return Response({"detail": "Give a valid bank and chapter."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            return Response(bank.chapter_questions(key, chapter))
        except LookupError as e:
            return Response({"detail": str(e)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except Exception:
            return Response({"detail": "The college question bank could not be reached."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
