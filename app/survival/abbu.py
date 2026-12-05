"""Apple Contacts archives (.abbu, "File → Export → Contacts Archive…"). Stdlib only.

An .abbu is a folder: AddressBook-v22.abcddb (SQLite) at the top and one more per account under
Sources/<id>/, each usually with a -wal journal holding recent changes. The browser sends each
database with its journal; we apply the journal and read the database in memory, so the contacts
are never written to disk unencrypted.
"""
from __future__ import annotations

import re
import secrets
import sqlite3
import struct

MAX_BYTES = 128 * 1024 * 1024


def _checksum(data: bytes, s0: int, s1: int, big: bool) -> tuple[int, int]:
    words = struct.unpack((">" if big else "<") + f"{len(data) // 4}I", data)
    for i in range(0, len(words), 2):
        s0 = (s0 + words[i] + s1) & 0xFFFFFFFF
        s1 = (s1 + words[i + 1] + s0) & 0xFFFFFFFF
    return s0, s1


def apply_wal(db: bytes, wal: bytes) -> bytes:
    """The database as SQLite would see it after a checkpoint: every committed frame of the journal applied."""
    out = bytearray(db)
    _replay(out, wal)
    if len(out) >= 20:
        out[18:20] = b"\x01\x01"   # rollback-journal mode: an in-memory copy has no journal file
    return bytes(out)


def _replay(out: bytearray, wal: bytes) -> None:
    if len(wal) < 32:
        return
    magic, _version, page_size, _seq, salt1, salt2, c1, c2 = struct.unpack(">8I", wal[:32])
    if magic not in (0x377F0682, 0x377F0683) or page_size < 512 or page_size & (page_size - 1):
        return
    big = magic == 0x377F0683
    s = _checksum(wal[:24], 0, 0, big)
    if s != (c1, c2):
        return
    pending, i = [], 32
    while i + 24 + page_size <= len(wal):
        page, size, f1, f2, k1, k2 = struct.unpack(">6I", wal[i:i + 24])
        data = wal[i + 24:i + 24 + page_size]
        if (f1, f2) != (salt1, salt2):
            break
        s = _checksum(wal[i:i + 8] + data, *s, big)
        if s != (k1, k2):
            break
        pending.append((page, data))
        if size:   # commit frame: everything so far is part of the database
            for number, content in pending:
                end = number * page_size
                if len(out) < end:
                    out.extend(b"\0" * (end - len(out)))
                out[end - page_size:end] = content
            del out[size * page_size:]
            pending = []
        i += 24 + page_size


def _label(raw: str | None) -> str:
    m = re.fullmatch(r"_\$!<(.+)>!\$_", raw or "")
    return (m[1] if m else raw or "").lower()


def read_contacts(db: bytes, wal: bytes = b"") -> list[dict]:
    """Contacts with at least one phone number → [{id, name, phone, relation, note}]."""
    if len(db) + len(wal) > MAX_BYTES or not db.startswith(b"SQLite format 3\0"):
        raise ValueError("not an Apple Contacts database")
    conn = sqlite3.connect(":memory:")
    try:
        conn.deserialize(apply_wal(db, wal))
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"ZABCDRECORD", "ZABCDPHONENUMBER"} <= tables:
            raise ValueError("not an Apple Contacts database")
        phones: dict[int, list[tuple]] = {}
        for owner, number, label, primary, order in conn.execute(
                "SELECT ZOWNER, ZFULLNUMBER, ZLABEL, ZISPRIMARY, ZORDERINGINDEX FROM ZABCDPHONENUMBER"
                " WHERE ZOWNER IS NOT NULL AND ZFULLNUMBER IS NOT NULL AND trim(ZFULLNUMBER) != ''"):
            rank = (0 if primary else 1, 0 if _label(label) in ("mobile", "iphone", "celular") else 1, order or 0)
            phones.setdefault(owner, []).append((rank, str(number).strip()))
        notes = {}
        if "ZABCDNOTE" in tables:
            notes = {k: v for k, v in conn.execute("SELECT ZCONTACT, ZTEXT FROM ZABCDNOTE WHERE ZTEXT IS NOT NULL")}
        out = []
        for pk, first, middle, last, org, nick in conn.execute(
                "SELECT Z_PK, ZFIRSTNAME, ZMIDDLENAME, ZLASTNAME, ZORGANIZATION, ZNICKNAME FROM ZABCDRECORD"):
            numbers = [n for _, n in sorted(phones.get(pk, []))]
            numbers = list(dict.fromkeys(numbers))
            if not numbers:
                continue
            name = " ".join(p.strip() for p in (first, middle, last) if p and p.strip()) or (org or nick or "").strip()
            note = str(notes.get(pk) or "").strip()
            if len(numbers) > 1:
                note = (note + "\n" if note else "") + "+ " + ", ".join(numbers[1:])
            out.append({"id": secrets.token_hex(8), "name": name[:300], "phone": numbers[0][:100],
                        "relation": "", "note": note[:10000]})
        return out
    except sqlite3.DatabaseError:
        raise ValueError("damaged Apple Contacts database") from None
    finally:
        conn.close()
