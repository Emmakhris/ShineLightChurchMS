"""SMS providers. Choose one with SMS_BACKEND in .env: console (default), arkesel or hubtel.

Each backend's send() takes a sender ID, a list of numbers in 233XXXXXXXXX form and the text,
and returns a list of (number, ok, reference_or_error).
"""
import base64
import json
import logging
import urllib.error
import urllib.request

from django.conf import settings

log = logging.getLogger(__name__)

# Tests read what was "sent" from here when SMS_BACKEND is "locmem".
outbox = []


def normalise_phone(raw):
    """Turns Ghanaian numbers like 024 123 4567 or +233 24 123 4567 into 233241234567."""
    if not raw:
        return None
    digits = "".join(ch for ch in str(raw) if ch.isdigit())
    if digits.startswith("00"):
        digits = digits[2:]
    if len(digits) == 10 and digits.startswith("0"):
        digits = "233" + digits[1:]
    if len(digits) == 9:
        digits = "233" + digits
    if len(digits) == 12 and digits.startswith("233"):
        return digits
    if 11 <= len(digits) <= 15 and not digits.startswith("0"):
        return digits  # another country's number, already international
    return None


def _post_json(url, payload, headers):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    for k, v in headers.items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read().decode() or "{}"
        return resp.status, json.loads(body)


class ConsoleBackend:
    """Writes messages to the log instead of sending. Safe default for testing."""

    def send(self, sender, numbers, text):
        for n in numbers:
            log.info("SMS from %s to %s: %s", sender, n, text)
            print(f"[SMS] {sender} -> {n}: {text}")
        return [(n, True, "console") for n in numbers]


class LocmemBackend:
    def send(self, sender, numbers, text):
        for n in numbers:
            outbox.append({"sender": sender, "to": n, "text": text})
        return [(n, True, f"locmem-{len(outbox)}") for n in numbers]


class ArkeselBackend:
    """Arkesel SMS API v2: POST JSON {sender, message, recipients} with an api-key header."""

    def send(self, sender, numbers, text):
        url = getattr(settings, "ARKESEL_SMS_URL", "https://sms.arkesel.com/api/v2/sms/send")
        try:
            status, data = _post_json(url, {"sender": sender, "message": text, "recipients": numbers},
                                      {"api-key": settings.ARKESEL_API_KEY})
        except (urllib.error.URLError, ValueError) as exc:
            return [(n, False, f"Arkesel error: {exc}"[:255]) for n in numbers]
        ok = status == 200 and str(data.get("status", "")).lower() == "success"
        if not ok:
            return [(n, False, f"Arkesel: {data.get('message', status)}"[:255]) for n in numbers]
        refs = {item.get("recipient"): item.get("id", "") for item in data.get("data", []) if isinstance(item, dict)}
        return [(n, True, str(refs.get(n, ""))) for n in numbers]


class HubtelBackend:
    """Hubtel batch SMS: POST JSON {From, Recipients, Content} with Basic auth (client ID and secret)."""

    def send(self, sender, numbers, text):
        url = getattr(settings, "HUBTEL_SMS_URL", "https://sms.hubtel.com/v1/messages/batch/simple/send")
        token = base64.b64encode(f"{settings.HUBTEL_CLIENT_ID}:{settings.HUBTEL_CLIENT_SECRET}".encode()).decode()
        try:
            status, data = _post_json(url, {"From": sender, "Recipients": numbers, "Content": text},
                                      {"Authorization": f"Basic {token}"})
        except (urllib.error.URLError, ValueError) as exc:
            return [(n, False, f"Hubtel error: {exc}"[:255]) for n in numbers]
        if status not in (200, 201):
            return [(n, False, f"Hubtel: HTTP {status}") for n in numbers]
        refs = {item.get("recipient"): item.get("messageId", "") for item in data.get("data", []) if isinstance(item, dict)}
        return [(n, True, str(refs.get(n, data.get("batchId", "")))) for n in numbers]


BACKENDS = {"console": ConsoleBackend, "locmem": LocmemBackend, "arkesel": ArkeselBackend, "hubtel": HubtelBackend}


def get_backend():
    name = getattr(settings, "SMS_BACKEND", "console").lower()
    return BACKENDS.get(name, ConsoleBackend)()
