"""The OTP service (POST /v1/otp/send and /v1/otp/verify, with an X-API-Key).

Set OTP_API_URL and OTP_API_KEY in the server settings. The key stays on the server; the browser never sees it.
With DEBUG on and no key, a local code is used so the screens can be tried without the service.
"""

import json
import logging
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)


class OtpError(Exception):
    def __init__(self, message, code=""):
        super().__init__(message)
        self.code = code


def _configured():
    return bool(getattr(settings, "OTP_API_KEY", ""))


def _post(path, body):
    """POST to the hub. A sleeping hub (free hosting) answers 502/503/504 while it wakes, so try again a few times."""
    last = "The OTP service could not be reached. Try again in a moment."
    for attempt in range(3):
        req = urllib.request.Request(
            settings.OTP_API_URL.rstrip("/") + path,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "X-API-Key": settings.OTP_API_KEY},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as res:
                return json.loads(res.read() or b"{}")
        except urllib.error.HTTPError as exc:
            if exc.code in (502, 503, 504):
                last = "The OTP service is waking up. Try again in a few seconds."
                time.sleep(3)
                continue
            try:
                detail = json.loads(exc.read() or b"{}")
            except ValueError:
                detail = {}
            msg = str(detail.get("message") or detail.get("detail") or detail.get("error") or f"OTP service said {exc.code}")
            if detail.get("retry_after"):
                msg += f" ({detail['retry_after']} seconds)"
            raise OtpError(msg, str(detail.get("code") or ""))
        except (urllib.error.URLError, TimeoutError, OSError):
            log.warning("OTP service unreachable (try %s)", attempt + 1)
            last = "The OTP service could not be reached. Try again in a moment."
    raise OtpError(last)


def phone_e164(raw):
    """"98450 12345", "09845012345" or "+91 98450 12345" -> "+919845012345". Empty if it is not a phone number."""
    digits = "".join(ch for ch in str(raw or "") if ch.isdigit())
    if str(raw or "").strip().startswith("+") and 10 <= len(digits) <= 15:
        return "+" + digits
    if len(digits) == 12 and digits.startswith("91"):
        return "+" + digits
    digits = digits[1:] if len(digits) == 11 and digits.startswith("0") else digits
    return "+91" + digits if len(digits) == 10 else ""


def send_otp(user_ref, destination, purpose="gate_pass", channel="app"):
    """Ask the service to send a code. Returns (request_id, dev_code or None, seconds it stays valid)."""
    if not _configured():
        if not settings.DEBUG:
            raise OtpError("The OTP service is not set up on the server (OTP_API_KEY).")
        code = f"{secrets.randbelow(900000) + 100000}"
        rid = f"dev-{secrets.token_hex(6)}"
        cache.set(f"otp:{rid}", code, 600)
        return rid, code, 600
    data = _post("/v1/otp/send", {"user_ref": str(user_ref), "destination": destination, "purpose": purpose, "channel": channel})
    rid = data.get("request_id") or data.get("id")
    if not rid:
        raise OtpError("The OTP service did not return a request id.")
    return str(rid), None, int(data.get("expires_in") or 600)


def verify_otp(request_id, code):
    if str(request_id).startswith("dev-"):
        if settings.DEBUG and cache.get(f"otp:{request_id}") == str(code):
            cache.delete(f"otp:{request_id}")
            return True
        return False
    data = _post("/v1/otp/verify", {"request_id": request_id, "code": str(code)})
    return bool(data.get("verified") if "verified" in data else data.get("valid") if "valid" in data else data.get("success", False))


def inbox_codes(user_ref):
    """The codes waiting in this user's app inbox: [{"code", "expires_in", "purpose_label"}]. Empty in dev mode."""
    if not _configured():
        return []
    req = urllib.request.Request(
        f"{settings.OTP_API_URL.rstrip('/')}/v1/otp/inbox?user_ref={urllib.parse.quote(str(user_ref))}",
        headers={"X-API-Key": settings.OTP_API_KEY},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            return json.loads(res.read() or b"{}").get("codes", [])
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        raise OtpError("The OTP service could not be reached. Try again in a moment.")
