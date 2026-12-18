"""OMR sheet evaluation and OCR worker utilities."""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def evaluate_omr_submission(payload: dict[str, Any]) -> dict[str, Any]:
    """Evaluate student OMR bubble answers against master set answer key."""
    student_roll = payload.get("studentRollNumber") or "N/A"
    student_name = payload.get("studentName") or "Anonymous Student"
    set_code = payload.get("setCode") or "P"
    raw_answers = payload.get("studentAnswers") or {}
    raw_key = payload.get("masterAnswerKey") or {}
    marks_per_question = float(payload.get("marksPerQuestion", 1) or 1)
    negative_marks = float(payload.get("negativeMarks", 0) or 0)

    # Normalize string/int question numbers
    master_key = {int(k): str(v).upper().strip() for k, v in raw_key.items()}
    student_answers = {int(k): str(v).upper().strip() for k, v in raw_answers.items() if v is not None}

    total_questions = max(master_key.keys(), default=len(master_key))
    correct_count = 0
    wrong_count = 0
    unattempted_count = 0
    details: list[dict[str, Any]] = []

    for q_num in range(1, total_questions + 1):
        correct = master_key.get(q_num, "")
        student_ans = student_answers.get(q_num) or None
        if not student_ans:
            unattempted_count += 1
            details.append(
                {
                    "qNumber": q_num,
                    "studentAnswer": None,
                    "correctAnswer": correct,
                    "status": "UNATTEMPTED",
                    "marksAwarded": 0,
                }
            )
        elif student_ans == correct:
            correct_count += 1
            details.append(
                {
                    "qNumber": q_num,
                    "studentAnswer": student_ans,
                    "correctAnswer": correct,
                    "status": "CORRECT",
                    "marksAwarded": marks_per_question,
                }
            )
        else:
            wrong_count += 1
            details.append(
                {
                    "qNumber": q_num,
                    "studentAnswer": student_ans,
                    "correctAnswer": correct,
                    "status": "WRONG",
                    "marksAwarded": -negative_marks,
                }
            )

    positive_marks = correct_count * marks_per_question
    negative_deducted = wrong_count * negative_marks
    net_score = max(0.0, positive_marks - negative_deducted)
    max_score = total_questions * marks_per_question
    percentage = round((net_score / max_score) * 100, 2) if max_score > 0 else 0.0

    return {
        "studentRollNumber": student_roll,
        "studentName": student_name,
        "setCode": set_code,
        "totalQuestions": total_questions,
        "attempted": correct_count + wrong_count,
        "correctCount": correct_count,
        "wrongCount": wrong_count,
        "unattemptedCount": unattempted_count,
        "positiveMarks": positive_marks,
        "negativeMarks": negative_deducted,
        "netScore": net_score,
        "maxScore": max_score,
        "percentage": percentage,
        "questionDetails": details,
    }


def extract_ocr_text_from_image(image_bytes: bytes) -> dict[str, Any]:
    """Run OCR/OMR preprocessing inside Celery worker (OpenCV + Tesseract/PaddleOCR when installed)."""
    try:
        import cv2  # type: ignore
        import numpy as np  # type: ignore
        import pytesseract  # type: ignore
    except ImportError as exc:
        logger.info("Vision/OCR optional packages not installed locally: %s", exc)
        return {"engine": "unavailable", "text": "", "status": "VISION_EXTRAS_NOT_INSTALLED"}

    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if image is None:
        return {"engine": "opencv+tesseract", "text": "", "status": "INVALID_IMAGE"}

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]
    text = pytesseract.image_to_string(thresh)
    return {"engine": "opencv+tesseract", "text": text.strip(), "status": "OK"}
