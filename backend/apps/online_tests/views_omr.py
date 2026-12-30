"""OMR evaluator for offline tests, mounted under /api/online-tests/."""

from __future__ import annotations

from django.http import FileResponse
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import StudentProfile
from apps.accounts.models import Role
from apps.common.permissions import roles
from apps.online_tests import omr
from apps.online_tests.models import OmrSheet, OnlineTest

STAFF = roles(Role.ADMIN, Role.PRINCIPAL, Role.TEACHER)
MAX_FILES = 40
MAX_BYTES = 12 * 1024 * 1024


def _sheet_row(s: OmrSheet) -> dict:
    return {
        "id": s.id, "file_name": s.file_name, "exam": s.exam, "status": s.status, "error": s.error,
        "roll_number": s.roll_number, "series": s.series, "student_id": s.student_id,
        "student_name": s.student.user.full_name if s.student_id else "", "graded": s.graded,
        "marked": sum(1 for v in (s.answers or {}).values() if str(v).upper() in ("A", "B", "C", "D")),
    }


class OmrSheetsView(APIView):
    permission_classes = (STAFF,)
    parser_classes = (MultiPartParser, FormParser)

    def get(self, request, test_id: int):
        test = OnlineTest.objects.filter(id=test_id).first()
        if not test:
            return Response({"error": "Test not found."}, status=status.HTTP_404_NOT_FOUND)
        omr.reap_stuck(test.id)
        sheets = OmrSheet.objects.filter(test=test).select_related("student__user")
        return Response({
            "sheets": [_sheet_row(s) for s in sheets],
            "exam": omr.guess_exam(test.title), "question_count": test.questions.count(),
            "students": [
                {"id": st.id, "name": st.user.full_name, "register_number": st.register_number or "", "roll_number": st.roll_number}
                for st in StudentProfile.objects.filter(school_class_id__in=test.class_ids()).select_related("user").order_by("school_class_id", "roll_number")
            ],
        })

    def post(self, request, test_id: int):
        test = OnlineTest.objects.filter(id=test_id).first()
        if not test:
            return Response({"error": "Test not found."}, status=status.HTTP_404_NOT_FOUND)
        if test.mode != OnlineTest.Mode.OFFLINE:
            return Response({"error": "OMR sheets are for offline tests."}, status=status.HTTP_400_BAD_REQUEST)
        if not test.questions.exists():
            return Response({"error": "This test has no question paper with answers yet."}, status=status.HTTP_400_BAD_REQUEST)
        exam = str(request.data.get("exam") or omr.guess_exam(test.title)).lower()
        if exam not in omr.EXAMS:
            return Response({"error": "Pick the sheet layout: NEET, KCET or JEE."}, status=status.HTTP_400_BAD_REQUEST)
        files = request.FILES.getlist("files")[:MAX_FILES]
        if not files:
            return Response({"error": "Choose at least one sheet photo or scan."}, status=status.HTTP_400_BAD_REQUEST)
        made = []
        for f in files:
            if f.size > MAX_BYTES or not (f.content_type or "").startswith("image/"):
                continue
            sheet = OmrSheet.objects.create(test=test, image=f, file_name=f.name[:200], exam=exam)
            omr.queue_scan(sheet.id)
            made.append(sheet.id)
        if not made:
            return Response({"error": "Only pictures (JPG or PNG) up to 12 MB can be read."}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"queued": len(made)}, status=status.HTTP_201_CREATED)


class OmrSheetDetailView(APIView):
    permission_classes = (STAFF,)

    def patch(self, request, test_id: int, sheet_id: int):
        """Say which student a sheet belongs to (when the roll number could not be matched) and grade it."""
        sheet = OmrSheet.objects.select_related("test").filter(id=sheet_id, test_id=test_id).first()
        if not sheet:
            return Response({"error": "Sheet not found."}, status=status.HTTP_404_NOT_FOUND)
        student = StudentProfile.objects.filter(id=request.data.get("student_id"), school_class_id__in=sheet.test.class_ids()).first()
        if not student:
            return Response({"error": "That student is not in this test's classes."}, status=status.HTTP_400_BAD_REQUEST)
        sheet.student = student
        sheet.save(update_fields=["student"])
        omr.grade(sheet)
        return Response({"ok": True})

    def delete(self, request, test_id: int, sheet_id: int):
        OmrSheet.objects.filter(id=sheet_id, test_id=test_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class OmrBlankSheetView(APIView):
    permission_classes = (STAFF,)

    def get(self, request, exam: str):
        path = omr.sheet_file(exam.lower())
        if not path:
            return Response({"error": "No sheet for that exam."}, status=status.HTTP_404_NOT_FOUND)
        return FileResponse(open(path, "rb"), as_attachment=True, filename=f"{exam.upper()} OMR sheet.png")
