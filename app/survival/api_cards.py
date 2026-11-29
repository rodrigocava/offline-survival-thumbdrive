"""Loopback-only emergency card downloads; personal data is never retained."""

import json
from pathlib import Path
import shutil
import tempfile

from . import cards


_FIELDS = {"name", "birth_date", "blood_type", "allergies", "medications",
           "conditions", "address", "notes"}
_CONTACT_FIELDS = {"name", "relation", "phone"}
_MAX_BODY = 1024 * 1024


def _strings(record, fields):
    if not isinstance(record, dict) or any(key not in fields for key in record):
        raise ValueError("Invalid profile or contact fields")
    if any(not isinstance(value, str) or len(value) > 200 for value in record.values()):
        raise ValueError("Fields must be strings of at most 200 characters")


def _validate(body):
    if not isinstance(body, dict):
        raise ValueError("Expected a JSON object")
    profiles = body.get("profiles")
    if not isinstance(profiles, list) or not 1 <= len(profiles) <= 10:
        raise ValueError("Provide 1–10 profiles")
    for profile in profiles:
        if not isinstance(profile, dict):
            raise ValueError("Each profile must be an object")
        _strings({key: value for key, value in profile.items() if key != "contacts"}, _FIELDS)
        if not profile.get("name", "").strip():
            raise ValueError("Each person needs a name")
        contacts = profile.get("contacts", [])
        if not isinstance(contacts, list) or len(contacts) > 6:
            raise ValueError("Provide at most 6 contacts per person")
        for contact in contacts:
            _strings(contact, _CONTACT_FIELDS)
    _strings({key: body[key] for key in ("lang", "country", "paper") if key in body},
             {"lang", "country", "paper"})
    if body.get("paper", "A4") not in ("A4", "letter"):
        raise ValueError("Paper must be A4 or letter")


def handle(handler, path: str, query: dict) -> bool:
    """Return whether this module handled the request (query is unused)."""
    if path != "/api/cards":
        return False
    if handler.client_address[0] not in ("127.0.0.1", "::1"):
        handler.json(403, {"error": "Loopback clients only"})
        return True
    if handler.command != "POST":
        handler.json(405, {"error": "Use POST"})
        return True
    try:
        length = int(handler.headers.get("Content-Length", "0"))
        if not 0 < length <= _MAX_BODY:
            raise ValueError("Invalid request length")
        raw = handler.rfile.read(length)
        if len(raw) != length:
            raise ValueError("Incomplete request body")
        body = json.loads(raw.decode("utf-8"))
        _validate(body)
    except (ValueError, UnicodeError, RecursionError):
        handler.json(400, {"error": "Invalid cards request: provide 1–10 named people, "
                          "strings up to 200 characters, at most 6 contacts each, and A4 or letter paper"})
        return True

    country = body.get("country", "")
    try:
        config = json.loads((Path(handler.svc.L.root) / "config.json").read_text(encoding="utf-8"))
        configured = config.get("country") if isinstance(config, dict) else None
        if isinstance(configured, str) and configured.strip() and len(configured) <= 200:
            country = configured
    except (OSError, ValueError, UnicodeError):
        pass

    # Close the file before ReportLab opens it, including on Windows. The context
    # removes the PDF even if generation or streaming raises (e.g. disconnection).
    with tempfile.TemporaryDirectory(prefix="survival-cards-") as directory:
        output = Path(directory) / "emergency-cards.pdf"
        cards.build_cards(body["profiles"], country, output,
                          body.get("lang", "en"), body.get("paper", "A4"))
        with output.open("rb") as stream:
            handler.send_response(200)
            handler.send_header("Content-Type", "application/pdf")
            handler.send_header("Content-Disposition", 'attachment; filename="emergency-cards.pdf"')
            handler.send_header("Content-Length", str(output.stat().st_size))
            handler.send_header("Cache-Control", "no-store")
            handler.end_headers()
            shutil.copyfileobj(stream, handler.wfile, length=64 * 1024)
    return True
