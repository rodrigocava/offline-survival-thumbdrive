"""Loopback-only vault API. The shell dispatches /api/vault/* here."""
from __future__ import annotations

import json
from pathlib import Path
import threading
from urllib.parse import quote

from cryptography.exceptions import InvalidTag

from . import abbu, otp
from .vault import LockedError, MAX_FILE_SIZE, Vault

_instances_lock = threading.Lock()
JSON_LIMIT = 8 * 1024 * 1024
VCF_LIMIT = 16 * 1024 * 1024


class BodyError(ValueError):
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


def _length(handler, limit):
    if handler.headers.get("Transfer-Encoding"):
        raise BodyError("Content-Length required", 411)
    raw = handler.headers.get("Content-Length")
    if raw is None:
        raise BodyError("Content-Length required", 411)
    if not raw.isascii() or not raw.isdecimal():
        raise BodyError("invalid Content-Length")
    size = int(raw)
    if size > limit:
        raise BodyError("request too large", 413)
    return size


def _body(handler, limit):
    size = _length(handler, limit)
    data = bytearray()
    while len(data) < size:
        part = handler.rfile.read(min(65536, size - len(data)))
        if not part:
            raise BodyError("incomplete request")
        data.extend(part)
    return bytes(data)


def _json(handler):
    try:
        value = json.loads(_body(handler, JSON_LIMIT))
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise BodyError("invalid JSON") from None
    if not isinstance(value, dict):
        raise BodyError("JSON object required")
    return value


def _vault(handler):
    root = Path(handler.svc.L.root).resolve()
    with _instances_lock:
        vault = getattr(handler.svc, "_personal_vault", None)
        if vault is None or vault.root.parent != root:
            if vault is not None:
                vault.lock()
            vault = Vault(root)
            handler.svc._personal_vault = vault
        return vault


def _query(query, name, default=""):
    value = query.get(name, [default])
    return value[0] if isinstance(value, list) and value else value


def _file(handler, vault, item_id):
    item = vault.item(item_id)
    chunks = vault.read_file(item_id)
    try:
        # Authenticate the first record before committing HTTP headers.
        first = next(chunks)
        handler.send_response(200)
        handler.send_header("Content-Type", item["mime"])
        handler.send_header("Content-Length", str(item["size"]))
        handler.send_header("Content-Disposition", "inline; filename*=UTF-8''" + quote(item["name"], safe=""))
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("X-Content-Type-Options", "nosniff")
        # Uploaded HTML/SVG must not gain access to the local app's APIs.
        handler.send_header("Content-Security-Policy", "sandbox; default-src 'none'; style-src 'unsafe-inline'")
        handler.end_headers()
        try:
            handler.wfile.write(first)
            for chunk in chunks:
                handler.wfile.write(chunk)
        except (InvalidTag, OSError, ValueError):
            # A later damaged record must terminate the response, never append JSON
            # to plaintext or advertise success with a complete Content-Length.
            handler.close_connection = True
    finally:
        chunks.close()


def handle(handler, path: str, query: dict) -> bool:
    if path != "/api/vault" and not path.startswith("/api/vault/"):
        return False

    def reply(code, data):
        if code >= 400:
            # Bodies rejected before consumption cannot become another request.
            handler.close_connection = True
        handler.json(code, data)

    if handler.client_address[0] not in ("127.0.0.1", "::1"):
        reply(403, {"error": "loopback clients only"})
        return True
    if not (Path(handler.svc.L.root) / "config.json").is_file():
        reply(404, {"error": "no kit"})
        return True
    try:
        vault = _vault(handler)
        vault.touch()
        action = path.removeprefix("/api/vault/")
        methods = {"status": "GET", "create": "POST", "unlock": "POST", "lock": "POST",
                   "items": "GET", "upload": "POST", "delete": "POST", "import-vcf": "POST", "import-abbu": "POST",
                   "contacts": "GET POST", "folder-create": "POST", "folder-rename": "POST",
                   "folder-move": "POST", "folder-delete": "POST", "move": "POST", "rename": "POST",
                   "otp": "GET", "otp-add": "POST", "otp-update": "POST", "otp-delete": "POST",
                   "otp-next": "POST", "otp-secret": "POST"}
        allowed = "GET" if action.startswith("file/") else methods.get(action)
        if allowed is None:
            reply(404, {"error": "not found"})
        elif handler.command not in allowed.split():
            reply(405, {"error": allowed + " required"})
        elif action == "status":
            reply(200, vault.status())
        elif action == "create":
            vault.create(_json(handler).get("passphrase"))
            reply(200, {"ok": True})
        elif action == "unlock":
            vault.unlock(_json(handler).get("passphrase"))
            reply(200, {"ok": True})
        elif action == "lock":
            if handler.headers.get("Content-Length") is not None or handler.headers.get("Transfer-Encoding"):
                _body(handler, JSON_LIMIT)
            vault.lock()
            reply(200, {"ok": True})
        else:
            if not vault.status()["unlocked"]:
                raise LockedError("locked")
            if action == "items":
                reply(200, {"items": vault.items(), "folders": vault.folders()})
            elif action == "contacts" and handler.command == "GET":
                reply(200, {"contacts": vault.contacts()})
            elif action == "contacts":
                vault.set_contacts(_json(handler).get("contacts"))
                reply(200, {"ok": True})
            elif action == "upload":
                size = _length(handler, MAX_FILE_SIZE)
                item = vault.upload(handler.rfile, _query(query, "name"), _query(query, "kind", "other"),
                                    _query(query, "mime", "application/octet-stream"), size=size,
                                    folder=_query(query, "folder", "") or None)
                reply(200, {"ok": True, "item": item})
            elif action.startswith("file/"):
                _file(handler, vault, action[5:])
            elif action == "delete":
                vault.delete(_json(handler).get("id"))
                reply(200, {"ok": True})
            elif action in ("folder-create", "folder-rename", "folder-move", "folder-delete", "move", "rename"):
                data = _json(handler)
                if action == "folder-create":
                    reply(200, {"folder": vault.create_folder(data.get("name"), data.get("parent"))})
                    return True
                if action == "folder-rename":
                    vault.rename_folder(data.get("id"), data.get("name"))
                elif action == "folder-move":
                    vault.move_folder(data.get("id"), data.get("parent"))
                elif action == "folder-delete":
                    vault.delete_folder(data.get("id"))
                elif action == "move":
                    vault.move_items(data.get("ids"), data.get("folder"))
                else:
                    vault.rename_item(data.get("id"), data.get("name"))
                reply(200, {"ok": True})
            elif action == "otp":
                reply(200, {"accounts": vault.otp_list()})
            elif action == "otp-add":
                data = _json(handler)
                if isinstance(data.get("text"), str):   # pasted or uploaded export: every otpauth link in it
                    entries, bad = otp.parse_text(data["text"])
                    if not entries:
                        raise ValueError("no 2FA links found")
                else:
                    entries, bad = [data.get("entry")], 0
                added, duplicates = vault.otp_add(entries)
                reply(200, {"added": added, "duplicates": duplicates, "unreadable": bad})
            elif action == "otp-update":
                data = _json(handler)
                vault.otp_update(data.get("id"), data)
                reply(200, {"ok": True})
            elif action == "otp-delete":
                vault.otp_delete(_json(handler).get("id"))
                reply(200, {"ok": True})
            elif action == "otp-next":
                reply(200, {"code": vault.otp_hotp_next(_json(handler).get("id"))})
            elif action == "otp-secret":
                # POST so the secrets are never in a URL, history or cache.
                reply(200, {"accounts": vault.otp_secret(_json(handler).get("id"))})
            elif action == "import-vcf":
                reply(200, {"added": vault.import_vcf(_body(handler, VCF_LIMIT))})
            elif action == "import-abbu":   # body: one AddressBook-v22.abcddb, then its -wal (?db=<bytes>)
                body = _body(handler, abbu.MAX_BYTES)
                split = int(_query(query, "db", str(len(body))))
                if not 0 < split <= len(body):
                    raise ValueError("bad split")
                reply(200, {"added": vault.add_contacts(abbu.read_contacts(body[:split], body[split:]))})
    except LockedError:
        reply(423, {"error": "locked"})
    except PermissionError:
        reply(403, {"error": "incorrect passphrase"})
    except FileExistsError:
        reply(409, {"error": "vault already exists"})
    except (FileNotFoundError, KeyError):
        reply(404, {"error": "not found"})
    except BodyError as exc:
        reply(exc.code, {"error": str(exc)})
    except InvalidTag:
        reply(500, {"error": "vault data damaged or authentication failed"})
    except (ValueError, TypeError):
        reply(400, {"error": "invalid vault request or data"})
    except OSError:
        reply(500, {"error": "vault could not be read or written"})
    return True
