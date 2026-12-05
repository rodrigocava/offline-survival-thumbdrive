"""Encrypted, local vault. No HTTP, plaintext temporary files, or private logging.

File format: SDV1, followed by length-prefixed (nonce + GCM ciphertext) records.
The encrypted index supplies the expected plaintext length, authenticating EOF too.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import quopri
import re
import secrets
import struct
import tempfile
import threading
import time
from datetime import datetime, timezone

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import otp

CHUNK_SIZE = 4 * 1024 * 1024
MAX_FILE_SIZE = 200 * 1024 * 1024
AUTO_LOCK_SECONDS = 15 * 60
CHECK = b"SurvivalDrive vault passphrase check v1"
KINDS = {"document", "photo", "other", "cards"}
MAX_FOLDERS = 2000
MAX_OTP = 2000


class LockedError(Exception):
    """The vault is locked (including an expired session)."""


def _atomic(path, write):
    fd, name = tempfile.mkstemp(prefix=".vault-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            write(stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def _seal(key, plain, aad):
    nonce = secrets.token_bytes(12)
    return nonce + AESGCM(key).encrypt(nonce, plain, aad)


def _open(key, data, aad):
    if len(data) < 28:
        raise InvalidTag
    return AESGCM(key).decrypt(data[:12], data[12:], aad)


class Vault:
    def __init__(self, kit):
        self.root = Path(kit) / "vault"
        self._mutex = threading.RLock()
        self._key = None
        self._index = None
        self._last_request = 0
        self._timer = None

    def _paths(self):
        # Never follow an existing vault/files symlink outside the kit.
        for path in (self.root, self.root / "files", self.root / "vault.json",
                     self.root / "index.enc"):
            if path.is_symlink():
                raise ValueError("invalid vault path")

    @property
    def exists(self):
        self._paths()
        return (self.root / "vault.json").is_file()

    def _expire(self):
        if self._key is not None and time.monotonic() - self._last_request >= AUTO_LOCK_SECONDS:
            self.lock()

    def _schedule(self):
        if self._timer:
            self._timer.cancel()
        remaining = max(0, AUTO_LOCK_SECONDS - (time.monotonic() - self._last_request))
        self._timer = threading.Timer(remaining, self._on_timeout)
        self._timer.daemon = True
        self._timer.start()

    def _on_timeout(self):
        with self._mutex:
            self._expire()
            if self._key is not None:
                self._schedule()

    def _touch(self, required=True):
        self._expire()
        if required and self._key is None:
            raise LockedError("locked")
        if self._key is not None:
            self._renew()

    def _renew(self):
        # Active streaming requests hold the mutex. Their completion starts a
        # fresh idle period even when a slow USB transfer took over 15 minutes.
        self._last_request = time.monotonic()
        self._schedule()

    def touch(self):
        """Record any vault request, without unlocking an expired session."""
        with self._mutex:
            self._touch(False)

    def status(self):
        with self._mutex:
            self._touch(False)
            return {"exists": self.exists, "unlocked": self._key is not None,
                    "items": len(self._index["items"]) if self._index else 0,
                    "contacts": len(self._index["contacts"]) if self._index else 0,
                    "otp": len(self._index.get("otp", [])) if self._index else 0,
                    "auto_lock_min": AUTO_LOCK_SECONDS // 60}

    @staticmethod
    def _derive(passphrase, kdf):
        if not isinstance(passphrase, str):
            raise ValueError("passphrase must be text")
        if (kdf.get("name"), kdf.get("n"), kdf.get("r"), kdf.get("p")) != ("scrypt", 2**15, 8, 1):
            raise ValueError("unsupported vault KDF")
        salt = base64.b64decode(kdf["salt_b64"], validate=True)
        if len(salt) != 16:
            raise ValueError("invalid vault salt")
        return bytearray(hashlib.scrypt(passphrase.encode("utf-8"), salt=salt,
                                       n=2**15, r=8, p=1, maxmem=128 * 1024 * 1024, dklen=32))

    @staticmethod
    def _wipe(key):
        if key is not None:
            key[:] = b"\0" * len(key)

    def create(self, passphrase):
        with self._mutex:
            if self.exists or (self.root / "index.enc").exists():
                raise FileExistsError("vault already exists")
            if not isinstance(passphrase, str) or len(passphrase) < 8:
                raise ValueError("passphrase must have at least 8 characters")
            self.root.mkdir(parents=True, exist_ok=True)
            (self.root / "files").mkdir(exist_ok=True)
            kdf = {"name": "scrypt", "n": 2**15, "r": 8, "p": 1,
                   "salt_b64": base64.b64encode(secrets.token_bytes(16)).decode("ascii")}
            key = self._derive(passphrase, kdf)
            try:
                index = {"items": [], "contacts": [], "folders": [], "otp": []}
                self._save_index(index, key)
                meta = {"version": 1, "kdf": kdf,
                        "check_b64": base64.b64encode(_seal(key, CHECK, b"check-v1")).decode("ascii")}
                _atomic(self.root / "vault.json", lambda f: f.write(json.dumps(meta).encode("utf-8")))
            except BaseException:
                self._wipe(key)
                raise
            self.lock()
            self._key, self._index = key, index
            self._last_request = time.monotonic()
            self._touch()

    def unlock(self, passphrase):
        with self._mutex:
            self._paths()
            self.lock()
            meta = json.loads((self.root / "vault.json").read_text(encoding="utf-8"))
            if meta.get("version") != 1:
                raise ValueError("unsupported vault version")
            key = self._derive(passphrase, meta["kdf"])
            try:
                try:
                    check = _open(key, base64.b64decode(meta["check_b64"], validate=True), b"check-v1")
                    if check != CHECK:
                        raise InvalidTag
                except InvalidTag:
                    raise PermissionError("incorrect passphrase") from None
                index = json.loads(_open(key, (self.root / "index.enc").read_bytes(), b"index-v1"))
                index.setdefault("folders", [])   # vaults made before folders and 2FA existed
                index.setdefault("otp", [])
            except BaseException:
                self._wipe(key)
                raise
            self._key, self._index = key, index
            self._last_request = time.monotonic()
            self._touch()

    def lock(self):
        with self._mutex:
            if self._timer:
                self._timer.cancel()
                self._timer = None
            self._wipe(self._key)
            self._key = self._index = None

    def _save_index(self, index, key=None):
        self._paths()
        data = _seal(self._key if key is None else key,
                     json.dumps(index, ensure_ascii=False).encode("utf-8"), b"index-v1")
        _atomic(self.root / "index.enc", lambda f: f.write(data))

    def items(self):
        with self._mutex:
            self._touch()
            return copy.deepcopy(self._index["items"])

    def _item(self, item_id):
        if not isinstance(item_id, str) or not re.fullmatch(r"[0-9a-f]{16}", item_id):
            raise KeyError("item not found")
        for item in self._index["items"]:
            if item["id"] == item_id:
                return item
        raise KeyError("item not found")

    def item(self, item_id):
        with self._mutex:
            self._touch()
            return dict(self._item(item_id))

    def _file(self, item_id):
        self._paths()
        path = self.root / "files" / (item_id + ".enc")
        if path.is_symlink():
            raise ValueError("invalid vault path")
        return path

    @staticmethod
    def _aad(item_id, number):
        return b"file-v1:" + item_id.encode("ascii") + struct.pack(">Q", number)

    def upload(self, stream, name, kind="other", mime="application/octet-stream", size=None, folder=None):
        """Read bounded chunks from a binary stream; size is required for HTTP streams."""
        with self._mutex:
            self._touch()
            if (not isinstance(name, str) or not name or len(name) > 512
                    or any(ord(c) < 32 or ord(c) == 127 for c in name)):
                raise ValueError("invalid file name")
            if kind not in KINDS:
                raise ValueError("invalid file kind")
            if not isinstance(mime, str) or not re.fullmatch(r"[\w!#$&^.+-]+/[\w!#$&^.+-]+", mime, re.ASCII):
                raise ValueError("invalid MIME type")
            if size is not None and (not isinstance(size, int) or not 0 <= size <= MAX_FILE_SIZE):
                raise ValueError("file exceeds 200 MB")
            folder = self._folder_id(folder)
            item_id = secrets.token_hex(8)
            while self._file(item_id).exists():
                item_id = secrets.token_hex(8)
            total = 0

            def write(out):
                nonlocal total
                out.write(b"SDV1")
                number = 0
                while True:
                    wanted = CHUNK_SIZE if size is None else min(CHUNK_SIZE, size - total)
                    # A stream may return short reads before EOF.
                    data = bytearray()
                    while len(data) < wanted:
                        part = stream.read(wanted - len(data))
                        if not part:
                            break
                        data.extend(part)
                    if size is not None and len(data) != wanted:
                        raise ValueError("incomplete upload")
                    if not data and number and (size is None or total == size):
                        break
                    total += len(data)
                    if total > MAX_FILE_SIZE:
                        raise ValueError("file exceeds 200 MB")
                    encrypted = _seal(self._key, bytes(data), self._aad(item_id, number))
                    out.write(struct.pack(">I", len(encrypted)))
                    out.write(encrypted)
                    number += 1
                    if (size is not None and total == size) or not data:
                        break

            path = self._file(item_id)
            _atomic(path, write)
            item = {"id": item_id, "name": name, "kind": kind, "mime": mime, "size": total,
                    "added": datetime.now(timezone.utc).isoformat(), "folder": folder}
            updated = {**self._index, "items": [*self._index["items"], item]}
            try:
                self._save_index(updated)
            except BaseException:
                path.unlink(missing_ok=True)
                raise
            self._index = updated
            self._renew()
            return dict(item)

    def read_file(self, item_id):
        """Yield authenticated chunks; also reject missing, extra or reordered records."""
        with self._mutex:
            self._touch()
            item = self._item(item_id)
            with self._file(item_id).open("rb") as stream:
                if stream.read(4) != b"SDV1":
                    raise InvalidTag
                remaining = item["size"]
                count = max(1, (remaining + CHUNK_SIZE - 1) // CHUNK_SIZE)
                for number in range(count):
                    expected = min(CHUNK_SIZE, remaining)
                    header = stream.read(4)
                    if len(header) != 4 or struct.unpack(">I", header)[0] != expected + 28:
                        raise InvalidTag
                    plain = _open(self._key, stream.read(expected + 28), self._aad(item_id, number))
                    remaining -= len(plain)
                    # Verify EOF before yielding the last chunk.
                    if number == count - 1 and stream.read(1):
                        raise InvalidTag
                    yield plain
            self._renew()

    def delete(self, item_id):
        with self._mutex:
            self._touch()
            self._item(item_id)
            path = self._file(item_id)
            updated = {**self._index, "items": [i for i in self._index["items"] if i["id"] != item_id]}
            self._save_index(updated)
            self._index = updated
            path.unlink(missing_ok=True)

    # Folders: {"id", "name", "parent"} (parent None = top level); files carry "folder".
    def _folder_id(self, folder):
        if folder in (None, ""):
            return None
        if not isinstance(folder, str) or not any(f["id"] == folder for f in self._index["folders"]):
            raise KeyError("folder not found")
        return folder

    @staticmethod
    def _clean_name(name):
        if (not isinstance(name, str) or not name.strip() or len(name) > 200
                or any(ord(c) < 32 or ord(c) == 127 for c in name)):
            raise ValueError("invalid name")
        return name.strip()

    def _commit(self, updated):
        self._save_index(updated)
        self._index = updated

    def folders(self):
        with self._mutex:
            self._touch()
            return copy.deepcopy(self._index["folders"])

    def create_folder(self, name, parent=None):
        with self._mutex:
            self._touch()
            name, parent = self._clean_name(name), self._folder_id(parent)
            if len(self._index["folders"]) >= MAX_FOLDERS:
                raise ValueError("too many folders")
            folder = {"id": secrets.token_hex(8), "name": name, "parent": parent}
            self._commit({**self._index, "folders": [*self._index["folders"], folder]})
            return dict(folder)

    def rename_folder(self, folder_id, name):
        with self._mutex:
            self._touch()
            folder_id, name = self._folder_id(folder_id), self._clean_name(name)
            if folder_id is None:
                raise KeyError("folder not found")
            self._commit({**self._index, "folders": [{**f, "name": name} if f["id"] == folder_id else f
                                                     for f in self._index["folders"]]})

    def _descendants(self, folder_id):
        out, todo = set(), [folder_id]
        while todo:
            current = todo.pop()
            for f in self._index["folders"]:
                if f["parent"] == current and f["id"] not in out:
                    out.add(f["id"])
                    todo.append(f["id"])
        return out

    def move_folder(self, folder_id, parent):
        with self._mutex:
            self._touch()
            folder_id, parent = self._folder_id(folder_id), self._folder_id(parent)
            if folder_id is None:
                raise KeyError("folder not found")
            if parent == folder_id or parent in self._descendants(folder_id):
                raise ValueError("a folder can't go inside itself")
            self._commit({**self._index, "folders": [{**f, "parent": parent} if f["id"] == folder_id else f
                                                     for f in self._index["folders"]]})

    def delete_folder(self, folder_id):
        """Removes the folder only; its files and subfolders move up one level (nothing is deleted)."""
        with self._mutex:
            self._touch()
            folder_id = self._folder_id(folder_id)
            if folder_id is None:
                raise KeyError("folder not found")
            parent = next(f["parent"] for f in self._index["folders"] if f["id"] == folder_id)
            folders = [{**f, "parent": parent} if f["parent"] == folder_id else f
                       for f in self._index["folders"] if f["id"] != folder_id]
            items = [{**i, "folder": parent} if i.get("folder") == folder_id else i for i in self._index["items"]]
            self._commit({**self._index, "folders": folders, "items": items})

    def move_items(self, item_ids, folder):
        with self._mutex:
            self._touch()
            folder = self._folder_id(folder)
            if not isinstance(item_ids, list) or not item_ids:
                raise ValueError("no files")
            wanted = {self._item(i)["id"] for i in item_ids}
            self._commit({**self._index, "items": [{**i, "folder": folder} if i["id"] in wanted else i
                                                   for i in self._index["items"]]})

    def rename_item(self, item_id, name):
        with self._mutex:
            self._touch()
            self._item(item_id)
            name = self._clean_name(name)
            self._commit({**self._index, "items": [{**i, "name": name} if i["id"] == item_id else i
                                                   for i in self._index["items"]]})

    # Two-factor accounts. Secrets stay in the encrypted index; list views get codes, not secrets.
    def otp_list(self, now=None):
        with self._mutex:
            self._touch()
            now = time.time() if now is None else now
            out = []
            for e in self._index["otp"]:
                view = {k: e[k] for k in ("id", "type", "issuer", "account", "note", "digits", "period", "algorithm")}
                if e["type"] == "totp":
                    view["code"] = otp.totp(e["secret"], now, e["period"], e["digits"], e["algorithm"])
                    view["next"] = otp.totp(e["secret"], now + e["period"], e["period"], e["digits"], e["algorithm"])
                    view["remaining"] = e["period"] - int(now) % e["period"]
                out.append(view)
            return out

    def otp_add(self, entries):
        with self._mutex:
            self._touch()
            clean = [otp.clean_entry(e, keep_id=False) for e in entries]
            existing = {(e["secret"], e["issuer"].lower(), e["account"].lower()) for e in self._index["otp"]}
            fresh = []
            for e in clean:
                key = (e["secret"], e["issuer"].lower(), e["account"].lower())
                if key not in existing:   # importing the same backup twice adds nothing
                    existing.add(key)
                    fresh.append(e)
            if len(self._index["otp"]) + len(fresh) > MAX_OTP:
                raise ValueError("too many 2FA accounts")
            self._commit({**self._index, "otp": [*self._index["otp"], *fresh]})
            return len(fresh), len(clean) - len(fresh)

    def _otp(self, entry_id):
        for e in self._index["otp"]:
            if e["id"] == entry_id:
                return e
        raise KeyError("2FA account not found")

    def otp_update(self, entry_id, fields):
        with self._mutex:
            self._touch()
            current = self._otp(entry_id)
            if not isinstance(fields, dict):
                raise ValueError("invalid 2FA entry")
            updated = otp.clean_entry({**current, **{k: v for k, v in fields.items() if k in ("issuer", "account", "note")}})
            self._commit({**self._index, "otp": [updated if e["id"] == entry_id else e for e in self._index["otp"]]})

    def otp_delete(self, entry_id):
        with self._mutex:
            self._touch()
            self._otp(entry_id)
            self._commit({**self._index, "otp": [e for e in self._index["otp"] if e["id"] != entry_id]})

    def otp_hotp_next(self, entry_id):
        """Counter-based accounts: return the next code and advance the counter."""
        with self._mutex:
            self._touch()
            e = self._otp(entry_id)
            if e["type"] != "hotp":
                raise ValueError("not a counter-based account")
            code = otp.hotp(e["secret"], e["counter"], e["digits"], e["algorithm"])
            self._commit({**self._index, "otp": [{**x, "counter": x["counter"] + 1} if x["id"] == entry_id else x
                                                 for x in self._index["otp"]]})
            return code

    def otp_secret(self, entry_id=None):
        """The secret(s) as otpauth links, only for an explicit "show QR" or "export" action."""
        with self._mutex:
            self._touch()
            entries = [self._otp(entry_id)] if entry_id else self._index["otp"]
            return [{"id": e["id"], "issuer": e["issuer"], "account": e["account"], "secret": e["secret"],
                     "uri": otp.to_uri(e)} for e in entries]

    def contacts(self):
        with self._mutex:
            self._touch()
            return copy.deepcopy(self._index["contacts"])

    def set_contacts(self, contacts):
        with self._mutex:
            self._touch()
            if not isinstance(contacts, list) or len(contacts) > 50000:
                raise ValueError("invalid contacts")
            clean, ids = [], set()
            for contact in contacts:
                if not isinstance(contact, dict):
                    raise ValueError("invalid contact")
                item_id = contact.get("id") or secrets.token_hex(8)
                if not isinstance(item_id, str) or not re.fullmatch(r"[0-9a-f]{16}", item_id) or item_id in ids:
                    raise ValueError("invalid contact id")
                ids.add(item_id)
                entry = {"id": item_id}
                for field in ("name", "phone", "relation", "note"):
                    value = contact.get(field, "")
                    if not isinstance(value, str) or len(value) > 10000:
                        raise ValueError("invalid contact field")
                    entry[field] = value
                clean.append(entry)
            updated = {**self._index, "contacts": clean}
            self._save_index(updated)
            self._index = updated

    def import_vcf(self, data):
        return self.add_contacts(parse_vcf(data))

    def add_contacts(self, contacts):
        """Append contacts, skipping ones already here (same name and phone digits). → number added."""
        key = lambda c: (c.get("name", "").strip().casefold(), re.sub(r"\D", "", c.get("phone", "")))
        with self._mutex:
            self._touch()
            seen = {key(c) for c in self._index["contacts"]}
            new = []
            for contact in contacts:
                if key(contact) not in seen:
                    seen.add(key(contact))
                    new.append(contact)
            if new:
                self.set_contacts([*self._index["contacts"], *new])
            return len(new)


def _unescape(value):
    return re.sub(r"\\([nN,;\\])", lambda m: "\n" if m[1].lower() == "n" else m[1], value)


def parse_vcf(data):
    """vCard 3/4 text, folding, grouped properties, TEL preferences and legacy QP."""
    text = data.decode("utf-8-sig", errors="replace") if isinstance(data, bytes) else data
    lines = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if lines and "ENCODING=QUOTED-PRINTABLE" in lines[-1].split(":", 1)[0].upper() and lines[-1].endswith("="):
            lines[-1] = lines[-1][:-1] + line.lstrip(" \t")
        elif line.startswith((" ", "\t")) and lines:
            lines[-1] += line[1:]
        else:
            lines.append(line)
    result, current = [], None
    for line in lines:
        if line.upper() == "BEGIN:VCARD":
            current = {"fn": "", "n": "", "phones": [], "note": ""}
            continue
        if line.upper() == "END:VCARD":
            if current is not None:
                name = current["fn"] or current["n"]
                phones = sorted(current["phones"], key=lambda p: p[0])
                if name or phones:
                    result.append({"id": secrets.token_hex(8), "name": name,
                                   "phone": phones[0][1] if phones else "", "relation": "", "note": current["note"]})
            current = None
            continue
        if current is None or ":" not in line:
            continue
        head, value = line.split(":", 1)
        parts = head.split(";")
        prop = parts[0].split(".")[-1].upper()
        params = {}
        for part in parts[1:]:
            key, _, val = part.partition("=")
            key, val = key.upper(), val.strip('"')
            params[key] = params[key] + "," + val if key == "TYPE" and key in params else val
        if params.get("ENCODING", "").upper() == "QUOTED-PRINTABLE":
            try:
                value = quopri.decodestring(value.encode("utf-8")).decode(params.get("CHARSET", "utf-8"), errors="replace")
            except LookupError:
                value = quopri.decodestring(value.encode("utf-8")).decode("utf-8", errors="replace")
        if prop == "FN":
            current["fn"] = _unescape(value)
        elif prop == "N":
            fields = re.split(r"(?<!\\);", value)
            fields += [""] * (5 - len(fields))
            current["n"] = " ".join(_unescape(fields[i]) for i in (3, 1, 2, 0, 4) if fields[i])
        elif prop == "TEL":
            pref = params.get("PREF", "100")
            rank = int(pref) if pref.isdigit() else 100
            if "PREF" in params.get("TYPE", "").upper().split(",") or ("PREF" in params and not params["PREF"]):
                rank = 1
            current["phones"].append((rank, _unescape(re.sub(r"^tel:", "", value, flags=re.I))))
        elif prop == "NOTE":
            current["note"] = _unescape(value)
    return result
