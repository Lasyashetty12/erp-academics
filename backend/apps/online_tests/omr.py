"""OMR sheet scanning for offline tests.

The image engine (backend/omr_engine, read through its scan_cli.py) runs in its own process: it is heavy on memory and
a crash there must not take the web worker down. A scan takes a while, so sheets are queued and scanned one at a time
in a background thread; the page polls for the result.
"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
import tempfile
import threading
import time
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import close_old_connections
from django.utils import timezone

from apps.academics.models import StudentProfile
from apps.online_tests.models import OmrSheet, OnlineTest, OnlineTestSubmission

log = logging.getLogger(__name__)

ENGINE_DIR = Path(settings.BASE_DIR) / "omr_engine"
EXAMS = ("neet", "kcet", "jee")
SCAN_TIMEOUT = 600
_one_at_a_time = threading.Semaphore(1)


def sheet_file(exam: str) -> Path | None:
    """The blank sheet to print for an exam layout."""
    name = "jee_generated.png" if exam == "jee" else "neet_kcet_generated.png"
    path = ENGINE_DIR / "references" / name
    return path if path.exists() else None


def guess_exam(title: str) -> str:
    low = (title or "").lower()
    for exam in EXAMS:
        if exam in low:
            return exam
    return "neet"


MAX_SIDE = 2400  # phone photos are far larger than the sheet needs; smaller means less memory and time
STUCK_AFTER = timedelta(minutes=12)


def _shrunk(image_path: str, scratch: str) -> str:
    """A copy of the photo no larger than MAX_SIDE on its long side (the original when it is already small)."""
    try:
        import cv2

        img = cv2.imread(image_path)
        if img is None or max(img.shape[:2]) <= MAX_SIDE:
            return image_path
        scale = MAX_SIDE / max(img.shape[:2])
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        out = str(Path(scratch) / "sheet.jpg")
        cv2.imwrite(out, img, [cv2.IMWRITE_JPEG_QUALITY, 92])
        return out
    except Exception:
        return image_path


def reap_stuck(test_id: int) -> None:
    """A scan whose worker was restarted or ran out of memory never reports back; stop showing it as running."""
    OmrSheet.objects.filter(
        test_id=test_id, status__in=[OmrSheet.Status.QUEUED, OmrSheet.Status.SCANNING], created_at__lt=timezone.now() - STUCK_AFTER,
    ).update(status=OmrSheet.Status.FAILED, error="The server stopped before this sheet was read (it may be too busy or short of memory). Remove it and try again, one sheet at a time.")


def _run_remote(image_path: str, exam: str) -> dict:
    """Scan on the separate OMR service (a Gradio app). A sleeping free host answers 502/503/504 while it wakes, so try again."""
    import base64
    import urllib.error
    import urllib.request

    base = settings.OMR_SERVICE_URL.rstrip("/") + "/gradio_api/call/scan"
    payload = json.dumps({"data": [base64.b64encode(Path(image_path).read_bytes()).decode(), exam, settings.OMR_SERVICE_KEY]}).encode()
    last = "The scanner service could not be reached."
    for _ in range(6):
        try:
            req = urllib.request.Request(base, data=payload, method="POST", headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as res:
                event_id = json.loads(res.read())["event_id"]
            # the answer comes back as a stream of events; the last "complete" one carries the result
            with urllib.request.urlopen(f"{base}/{event_id}", timeout=420) as res:
                event = ""
                for raw in res:
                    line = raw.decode("utf-8", "replace").strip()
                    if line.startswith("event:"):
                        event = line[6:].strip()
                    elif line.startswith("data:") and event == "complete":
                        data = json.loads(line[5:])
                        return data[0] if isinstance(data, list) and data else {"success": False, "error": "The scanner gave no answer."}
                    elif line.startswith("data:") and event == "error":
                        return {"success": False, "error": "The scanner service reported an error."}
            last = "The scanner service closed the connection."
        except urllib.error.HTTPError as exc:
            last = f"The scanner service said {exc.code}."
            time.sleep(15)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError):
            time.sleep(10)
    return {"success": False, "error": last}


def _run_engine(image_path: str, exam: str) -> dict:
    # cwd is a scratch folder: the engine writes debug pictures next to where it runs.
    with tempfile.TemporaryDirectory(prefix="omr_") as scratch:
        image_path = _shrunk(image_path, scratch)
        if getattr(settings, "OMR_SERVICE_URL", ""):
            return _run_remote(image_path, exam)
        proc = subprocess.run(
            [sys.executable, str(ENGINE_DIR / "scan_cli.py"), "--image", image_path, "--exam", exam],
            cwd=scratch, capture_output=True, text=True, timeout=SCAN_TIMEOUT,
        )
    out = (proc.stdout or "").strip().splitlines()
    for line in reversed(out):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                break
    return {"success": False, "error": (proc.stderr or "The sheet could not be read.")[-300:]}


def find_student(test: OnlineTest, roll: str) -> StudentProfile | None:
    """The student of this test's classes whose register number (or roll number) is what the sheet shows."""
    roll = (roll or "").strip()
    if not roll or "?" in roll or not roll.isdigit():
        return None
    in_class = StudentProfile.objects.filter(school_class_id__in=test.class_ids()).select_related("user")
    hit = in_class.filter(register_number=roll).first() or in_class.filter(register_number=roll.lstrip("0") or "0").first()
    if hit:
        return hit
    rolls = list(in_class.filter(roll_number=int(roll)))
    return rolls[0] if len(rolls) == 1 else None


def grade(sheet: OmrSheet) -> bool:
    """Score a read sheet against the test's questions and file it as the student's submission."""
    if not sheet.student_id or sheet.status != OmrSheet.Status.READ:
        return False
    questions = list(sheet.test.questions.all())
    if not questions:
        return False
    answers: dict[str, str] = {}
    marks = 0.0
    for n, q in enumerate(questions, start=1):
        given = str((sheet.answers or {}).get(str(n), "") or "").strip().upper()
        if given in ("A", "B", "C", "D"):
            answers[str(q.id)] = given
            if given == q.correct_option:
                marks += float(q.marks)
    OnlineTestSubmission.objects.update_or_create(
        test=sheet.test, student=sheet.student,
        defaults={"marks_obtained": marks, "answers": answers, "stats": {}, "submitted_at": timezone.now()},
    )
    sheet.graded = True
    sheet.save(update_fields=["graded"])
    return True


def _scan(sheet_id: int) -> None:
    close_old_connections()
    with _one_at_a_time:
        sheet = OmrSheet.objects.select_related("test").filter(id=sheet_id).first()
        if not sheet:
            return
        sheet.status = OmrSheet.Status.SCANNING
        sheet.save(update_fields=["status"])
        try:
            result = _run_engine(sheet.image.path, sheet.exam)
        except subprocess.TimeoutExpired:
            result = {"success": False, "error": "Reading the sheet took too long. Try a clearer, flatter photo."}
        except Exception as exc:  # recorded on the sheet so the teacher sees why
            log.exception("OMR scan failed")
            result = {"success": False, "error": str(exc)[:300]}
        if result.get("success"):
            sheet.status = OmrSheet.Status.READ
            sheet.roll_number = str(result.get("roll_number") or "")[:40]
            sheet.series = str(result.get("series") or "")[:10]
            sheet.answers = result.get("answers") or {}
            sheet.error = ""
            student = find_student(sheet.test, sheet.roll_number)
            if student and not OmrSheet.objects.filter(test=sheet.test, student=student, graded=True).exclude(id=sheet.id).exists():
                sheet.student = student
        else:
            sheet.status = OmrSheet.Status.FAILED
            sheet.error = str(result.get("error") or "The sheet could not be read.")[:500]
        sheet.save()
        if sheet.status == OmrSheet.Status.READ:
            grade(sheet)
    close_old_connections()


def queue_scan(sheet_id: int) -> None:
    threading.Thread(target=_scan, args=(sheet_id,), daemon=True).start()
