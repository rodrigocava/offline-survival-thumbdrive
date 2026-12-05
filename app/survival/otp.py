"""Two-factor (TOTP/HOTP) codes and the formats people back them up in. Stdlib only.

Entries live in the encrypted vault index; this module only parses, validates and computes.
Import accepts any text holding otpauth:// links (KeePassXC CSV, Aegis/2FAS/Bitwarden exports,
plain lists) and Google Authenticator's otpauth-migration:// transfer links.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import struct
import time
from urllib.parse import parse_qs, quote, unquote, urlsplit

ALGORITHMS = {"SHA1": hashlib.sha1, "SHA256": hashlib.sha256, "SHA512": hashlib.sha512}
URI = re.compile(r"otpauth(?:-migration)?://[^\s\"'<>,;]+", re.I)


def normalize_secret(secret: str) -> str:
    """Base32, upper case, no spaces/dashes/padding. Raises ValueError if it isn't valid base32."""
    if not isinstance(secret, str):
        raise ValueError("secret must be text")
    clean = re.sub(r"[\s\-=]", "", secret).upper()
    if not 16 <= len(clean) <= 256 or not re.fullmatch(r"[A-Z2-7]+", clean):
        raise ValueError("secret must be base32 (letters A–Z and digits 2–7), at least 16 characters")
    _key(clean)
    return clean


def _key(secret: str) -> bytes:
    return base64.b32decode(secret + "=" * (-len(secret) % 8))


def hotp(secret: str, counter: int, digits: int = 6, algorithm: str = "SHA1") -> str:
    mac = hmac.new(_key(secret), struct.pack(">Q", counter), ALGORITHMS[algorithm]).digest()
    offset = mac[-1] & 0x0F
    value = struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10 ** digits).zfill(digits)


def totp(secret: str, now: float | None = None, period: int = 30, digits: int = 6, algorithm: str = "SHA1") -> str:
    return hotp(secret, int((time.time() if now is None else now) // period), digits, algorithm)


def clean_entry(entry: dict, keep_id: bool = True) -> dict:
    """Validated copy of one entry, as stored in the vault index."""
    if not isinstance(entry, dict):
        raise ValueError("invalid 2FA entry")
    kind = str(entry.get("type", "totp")).lower()
    algorithm = str(entry.get("algorithm", "SHA1")).upper().replace("-", "")
    digits, period, counter = entry.get("digits", 6), entry.get("period", 30), entry.get("counter", 0)
    if kind not in ("totp", "hotp") or algorithm not in ALGORITHMS:
        raise ValueError("unsupported 2FA type or algorithm")
    try:
        digits, period, counter = int(digits), int(period), int(counter)
    except (TypeError, ValueError):
        raise ValueError("invalid 2FA numbers") from None
    if digits not in (6, 7, 8) or not 10 <= period <= 300 or not 0 <= counter < 2**63:
        raise ValueError("invalid 2FA digits, period or counter")
    out = {"id": entry.get("id") if keep_id else None, "type": kind,
           "issuer": entry.get("issuer", ""), "account": entry.get("account", ""), "note": entry.get("note", ""),
           "secret": normalize_secret(entry.get("secret", "")), "algorithm": algorithm,
           "digits": digits, "period": period, "counter": counter}
    for field in ("issuer", "account", "note"):
        if not isinstance(out[field], str) or len(out[field]) > (10000 if field == "note" else 300):
            raise ValueError("invalid 2FA text field")
        out[field] = out[field].strip()
    if not out["id"] or not isinstance(out["id"], str) or not re.fullmatch(r"[0-9a-f]{16}", out["id"]):
        out["id"] = secrets.token_hex(8)
    return out


def parse_uri(uri: str) -> dict:
    """otpauth://totp/Issuer:account?secret=…&issuer=…&digits=…&period=…&algorithm=…"""
    parts = urlsplit(uri.strip())
    if parts.scheme.lower() != "otpauth" or parts.netloc.lower() not in ("totp", "hotp"):
        raise ValueError("not an otpauth:// link")
    q = {k.lower(): v[0] for k, v in parse_qs(parts.query).items()}
    label = unquote(parts.path.lstrip("/"))
    issuer, _, account = label.partition(":") if ":" in label else ("", "", label)
    return clean_entry({"type": parts.netloc.lower(), "secret": q.get("secret", ""),
                        "issuer": q.get("issuer", issuer).strip(), "account": account.strip(),
                        "algorithm": q.get("algorithm", "SHA1"), "digits": q.get("digits", 6),
                        "period": q.get("period", 30), "counter": q.get("counter", 0)}, keep_id=False)


def to_uri(entry: dict) -> str:
    account = quote(entry["account"] or "account", safe="@")
    label = quote(entry["issuer"], safe="@") + ":" + account if entry["issuer"] else account
    q = f"secret={entry['secret']}&digits={entry['digits']}&algorithm={entry['algorithm']}"
    q += f"&issuer={quote(entry['issuer'], safe='')}" if entry["issuer"] else ""
    q += f"&counter={entry['counter']}" if entry["type"] == "hotp" else f"&period={entry['period']}"
    return f"otpauth://{entry['type']}/{label}?{q}"


def _varint(data: bytes, i: int) -> tuple[int, int]:
    shift = value = 0
    while True:
        if i >= len(data) or shift > 63:
            raise ValueError("damaged transfer data")
        b = data[i]
        i += 1
        value |= (b & 0x7F) << shift
        if not b & 0x80:
            return value, i
        shift += 7


def _fields(data: bytes):
    """Minimal protobuf reader: yields (field number, value) for varint and length-delimited fields."""
    i = 0
    while i < len(data):
        tag, i = _varint(data, i)
        number, wire = tag >> 3, tag & 7
        if wire == 0:
            value, i = _varint(data, i)
        elif wire == 2:
            size, i = _varint(data, i)
            if i + size > len(data):
                raise ValueError("damaged transfer data")
            value, i = data[i:i + size], i + size
        elif wire == 1:
            value, i = data[i:i + 8], i + 8
        elif wire == 5:
            value, i = data[i:i + 4], i + 4
        else:
            raise ValueError("damaged transfer data")
        yield number, value


def parse_migration(uri: str) -> list[dict]:
    """Google Authenticator 'Transfer accounts': otpauth-migration://offline?data=<base64 protobuf>."""
    parts = urlsplit(uri.strip())
    data = parse_qs(parts.query).get("data", [""])[0].replace(" ", "+")   # parse_qs turns a raw "+" into a space
    try:
        raw = base64.b64decode(data + "=" * (-len(data) % 4), altchars=b"-_" if "-" in data or "_" in data else None)
    except (ValueError, TypeError):
        raise ValueError("damaged transfer data") from None
    out = []
    for number, value in _fields(raw):
        if number != 1 or not isinstance(value, bytes):
            continue
        p = {"secret": b"", "name": "", "issuer": "", "algorithm": 1, "digits": 1, "type": 2, "counter": 0}
        for n, v in _fields(value):
            key = {1: "secret", 2: "name", 3: "issuer", 4: "algorithm", 5: "digits", 6: "type", 7: "counter"}.get(n)
            if key in ("name", "issuer"):
                p[key] = v.decode("utf-8", errors="replace")
            elif key:
                p[key] = v
        name = p["name"]
        if p["issuer"] and name.startswith(p["issuer"] + ":"):
            name = name[len(p["issuer"]) + 1:]
        out.append(clean_entry({
            "type": "hotp" if p["type"] == 1 else "totp",
            "secret": base64.b32encode(p["secret"]).decode("ascii").rstrip("="),
            "issuer": p["issuer"], "account": name.strip(),
            "algorithm": {2: "SHA256", 3: "SHA512"}.get(p["algorithm"], "SHA1"),
            "digits": 8 if p["digits"] == 2 else 6, "counter": p["counter"]}, keep_id=False))
    if not out:
        raise ValueError("no accounts in transfer data")
    return out


def parse_text(text: str) -> tuple[list[dict], int]:
    """Every otpauth link found in any text → (entries, number of links that couldn't be read)."""
    entries, bad = [], 0
    for match in URI.findall(text or ""):
        try:
            if match.lower().startswith("otpauth-migration"):
                entries.extend(parse_migration(match))
            else:
                entries.append(parse_uri(match))
        except ValueError:
            bad += 1
    return entries, bad
