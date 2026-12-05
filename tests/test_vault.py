"""Offline crypto/storage tests and handler contract checks (no sockets)."""
import io
import json
import struct
from types import SimpleNamespace

import pytest
from cryptography.exceptions import InvalidTag

import base64

from survival import api_vault, otp
from survival import vault as module
from survival.vault import CHUNK_SIZE, LockedError, Vault, parse_vcf

PASSPHRASE = "a long private passphrase"


@pytest.fixture
def vault(tmp_path):
    instance = Vault(tmp_path)
    instance.create(PASSPHRASE)
    yield instance
    instance.lock()


def test_create_unlock_wrong_passphrase_lock(tmp_path):
    vault = Vault(tmp_path)
    assert vault.status() == {"exists": False, "unlocked": False, "items": 0,
                              "contacts": 0, "otp": 0, "auto_lock_min": 15}
    with pytest.raises(ValueError):
        vault.create("short")
    vault.create(PASSPHRASE)
    key = vault._key
    assert vault.status()["unlocked"]
    with pytest.raises(FileExistsError):
        vault.create(PASSPHRASE)
    meta = json.loads((tmp_path / "vault/vault.json").read_text())
    assert meta["version"] == 1
    assert {k: meta["kdf"][k] for k in ("name", "n", "r", "p")} == {
        "name": "scrypt", "n": 2**15, "r": 8, "p": 1}
    vault.lock()
    assert key == bytearray(32)
    assert vault._key is None and vault._index is None
    with pytest.raises(LockedError):
        vault.items()
    with pytest.raises(PermissionError):
        vault.unlock("wrong password")
    assert not vault.status()["unlocked"]
    vault.unlock(PASSPHRASE)
    assert vault.items() == []
    vault.lock()


class ShortReads(io.BytesIO):
    def read(self, size=-1):
        assert 0 <= size <= CHUNK_SIZE, "must read bounded chunks"
        return super().read(min(size, 37001))


def test_stream_10mb_roundtrip_and_encrypted_metadata(vault):
    data = bytes(range(256)) * (10 * 1024 * 1024 // 256)
    item = vault.upload(ShortReads(data), "private-photo.jpg", "photo", "image/jpeg", len(data))
    assert item["size"] == len(data)
    chunks = list(vault.read_file(item["id"]))
    assert [len(chunk) for chunk in chunks] == [CHUNK_SIZE, CHUNK_SIZE, 2 * 1024 * 1024]
    assert b"".join(chunks) == data
    assert vault.status()["items"] == 1
    for path in vault.root.rglob("*"):
        if path.is_file():
            raw = path.read_bytes()
            assert b"private-photo.jpg" not in raw
            assert PASSPHRASE.encode() not in raw


@pytest.mark.parametrize("size", [0, 1, CHUNK_SIZE, CHUNK_SIZE + 1])
def test_chunk_boundaries(vault, size):
    item = vault.upload(io.BytesIO(b"x" * size), "file.bin")
    assert b"".join(vault.read_file(item["id"])) == b"x" * size


@pytest.mark.parametrize("damage", ["flip", "truncate", "append", "reorder", "swap"])
def test_chunk_tampering(vault, damage):
    item = vault.upload(io.BytesIO(b"a" * CHUNK_SIZE + b"b" * CHUNK_SIZE), "private.bin")
    path = vault.root / "files" / (item["id"] + ".enc")
    data = bytearray(path.read_bytes())
    first_end = 8 + struct.unpack(">I", data[4:8])[0]
    if damage == "flip":
        data[50] ^= 1
    elif damage == "truncate":
        data = data[:first_end]
    elif damage == "append":
        data += b"extra"
    elif damage == "reorder":
        data = data[:4] + data[first_end:] + data[4:first_end]
    else:
        second = vault.upload(io.BytesIO(b"c" * (CHUNK_SIZE * 2)), "second.bin")
        data = bytearray((vault.root / "files" / (second["id"] + ".enc")).read_bytes())
    path.write_bytes(data)
    with pytest.raises(InvalidTag):
        b"".join(vault.read_file(item["id"]))


def test_index_survives_restart(vault):
    item = vault.upload(io.BytesIO(b"confidential"), "document.pdf", "document", "application/pdf", 12)
    assert vault.import_vcf(b"BEGIN:VCARD\r\nVERSION:4.0\r\nFN:Alice\r\nTEL:+123\r\nEND:VCARD\r\n") == 1
    contacts = vault.contacts()
    contacts[0].update(relation="Sister", note="Emergency contact")
    vault.set_contacts(contacts)
    vault.lock()
    second = Vault(vault.root.parent)
    try:
        assert second.status()["exists"] and not second.status()["unlocked"]
        second.unlock(PASSPHRASE)
        assert second.items() == [item]
        assert second.contacts() == contacts
        assert b"".join(second.read_file(item["id"])) == b"confidential"
        second.delete(item["id"])
        assert second.items() == []
        assert not (second.root / "files" / (item["id"] + ".enc")).exists()
    finally:
        second.lock()


def test_auto_lock_timeout(vault, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: clock[0])
    vault.touch()
    key = vault._key
    clock[0] += 899
    assert vault.status()["unlocked"]  # vault requests renew the timeout
    clock[0] += 899
    assert vault.items() == []
    clock[0] += 900
    with pytest.raises(LockedError):
        vault.contacts()
    assert key == bytearray(32)
    assert vault._index is None
    assert not vault.status()["unlocked"]


def test_background_timeout_wipes_without_another_request(vault, monkeypatch):
    key = vault._key
    monkeypatch.setattr(module.time, "monotonic", lambda: vault._last_request + 901)
    vault._on_timeout()
    assert vault._key is None and vault._index is None
    assert key == bytearray(32)


def test_active_slow_stream_renews_idle_period(vault, monkeypatch):
    clock = [vault._last_request]
    monkeypatch.setattr(module.time, "monotonic", lambda: clock[0])
    class SlowStream(io.BytesIO):
        def read(self, size=-1):
            clock[0] += 901
            return super().read(size)
    item = vault.upload(SlowStream(b"slow USB"), "slow.bin", size=8)
    assert vault.status()["unlocked"]
    chunks = vault.read_file(item["id"])
    assert next(chunks) == b"slow USB"
    clock[0] += 901
    with pytest.raises(StopIteration):
        next(chunks)
    assert vault.status()["unlocked"]


def test_index_tampering_cannot_unlock(vault):
    vault.lock()
    path = vault.root / "index.enc"
    raw = bytearray(path.read_bytes())
    raw[-1] ^= 1
    path.write_bytes(raw)
    with pytest.raises(InvalidTag):
        vault.unlock(PASSPHRASE)
    assert vault._key is None and vault._index is None


def test_vcf_3_4_folding_escaping_types_and_qp():
    sample = b'''BEGIN:VCARD\r
VERSION:3.0\r
N:Doe;Jane;Anne;Dr.;Jr.\r
TEL;TYPE=HOME:+111\r
item1.TEL;TYPE=PREF;TYPE=CELL:+222\r
NOTE:First line\\nSecond line with comma\\, and semi\\;\r
 continued\r
END:VCARD\r
BEGIN:VCARD\r
VERSION:4.0\r
FN:Jos\xc3\xa9 Long\r
 Name\r
N:Ignored;Name;;;\r
TEL;TYPE=work;VALUE=uri;PREF=10:tel:+333\r
TEL;PREF=1:tel:+444\r
END:VCARD\r
BEGIN:VCARD\r
VERSION:3.0\r
FN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:Andr=C3=A9=\r
 Silva\r
NOTE;ENCODING=QUOTED-PRINTABLE:hello=0Aworld\r
END:VCARD\r
'''
    contacts = parse_vcf(sample)
    assert len(contacts) == 3
    assert contacts[0]["name"] == "Dr. Jane Anne Doe Jr."
    assert contacts[0]["phone"] == "+222"
    assert contacts[0]["note"] == "First line\nSecond line with comma, and semi;continued"
    assert contacts[1]["name"] == "José LongName"
    assert contacts[1]["phone"] == "+444"
    assert contacts[2]["name"] == "AndréSilva"
    assert contacts[2]["note"] == "hello\nworld"
    assert len({c["id"] for c in contacts}) == 3
    assert all(c["relation"] == "" for c in contacts)
    assert parse_vcf("not a vcard") == []


def test_incomplete_upload_and_index_failure_are_atomic(vault, monkeypatch):
    with pytest.raises(ValueError):
        vault.upload(io.BytesIO(b"small"), "file.bin", size=100)
    assert list((vault.root / "files").iterdir()) == []
    old = (vault.root / "index.enc").read_bytes()
    def fail(*args, **kwargs):
        raise OSError("disk unavailable")
    monkeypatch.setattr(vault, "_save_index", fail)
    with pytest.raises(OSError):
        vault.upload(io.BytesIO(b"secret"), "file.bin")
    assert vault.items() == []
    assert list((vault.root / "files").iterdir()) == []
    assert (vault.root / "index.enc").read_bytes() == old


def test_metadata_and_contact_validation(vault):
    for name, kind, mime in [("x\r\nInjected", "other", "text/plain"), ("x", "bad", "text/plain"),
                             ("x", "other", "text/html\r\nX: yes"), ("x", "other", "text/中文")]:
        with pytest.raises(ValueError):
            vault.upload(io.BytesIO(b"data"), name, kind, mime)
    with pytest.raises(ValueError):
        vault.set_contacts([{"note": 123}])
    with pytest.raises(KeyError):
        vault.item("../../vault.json")


class Handler:
    def __init__(self, svc, method="GET", body=None, address="127.0.0.1", headers=None):
        self.svc = svc
        self.client_address = (address, 50000)
        self.command = method
        self.rfile = io.BytesIO(body or b"")
        self.wfile = io.BytesIO()
        self.headers = {"Content-Length": str(len(body or b"")), **(headers or {})}
        self.sent_headers = {}
        self.close_connection = False
        self.code = self.result = None

    def json(self, code, result):
        self.code, self.result = code, result

    def send_response(self, code):
        self.code = code

    def send_header(self, key, value):
        self.sent_headers[key] = value

    def end_headers(self):
        pass


@pytest.fixture
def api(tmp_path):
    (tmp_path / "config.json").write_text("{}")
    svc = SimpleNamespace(L=SimpleNamespace(root=tmp_path))
    def request(action, method="GET", data=None, body=None, query=None, **kwargs):
        if data is not None:
            body = json.dumps(data).encode()
        handler = Handler(svc, method, body, **kwargs)
        assert api_vault.handle(handler, "/api/vault/" + action, query or {}) is True
        return handler
    yield request
    if hasattr(svc, "_personal_vault"):
        svc._personal_vault.lock()


def test_api_full_flow(api):
    assert api("status").result["exists"] is False
    assert api("items").code == 423
    assert api("create", "POST", {"passphrase": "short"}).code == 400
    assert api("create", "POST", {"passphrase": PASSPHRASE}).code == 200
    assert api("create", "POST", {"passphrase": PASSPHRASE}).code == 409
    uploaded = api("upload", "POST", body=b"file data", query={"name": ["café.pdf"], "kind": ["document"], "mime": ["application/pdf"]})
    assert uploaded.code == 200
    item = uploaded.result["item"]
    result = api("file/" + item["id"])
    assert result.code == 200 and result.wfile.getvalue() == b"file data"
    assert result.sent_headers["Cache-Control"] == "no-store"
    assert result.sent_headers["Content-Type"] == "application/pdf"
    assert result.sent_headers["Content-Disposition"].startswith("inline;")
    assert "caf%C3%A9.pdf" in result.sent_headers["Content-Disposition"]
    assert "sandbox" in result.sent_headers["Content-Security-Policy"]
    assert api("items").result["items"] == [item]
    assert api("lock", "POST", {}).code == 200
    for action in ("items", "contacts", "file/" + item["id"]):
        assert api(action).result == {"error": "locked"}
    assert api("unlock", "POST", {"passphrase": "wrong passphrase"}).code == 403
    assert api("unlock", "POST", {"passphrase": PASSPHRASE}).code == 200
    imported = api("import-vcf", "POST", body=b"BEGIN:VCARD\nVERSION:4.0\nFN:Friend\nTEL:+555\nEND:VCARD")
    assert imported.result == {"added": 1}
    contacts = api("contacts").result["contacts"]
    contacts[0]["note"] = "Call first"
    assert api("contacts", "POST", {"contacts": contacts}).code == 200
    assert api("contacts").result["contacts"] == contacts
    assert api("delete", "POST", {"id": item["id"]}).code == 200
    assert api("file/" + item["id"]).code == 404


def test_api_loopback_and_no_kit(tmp_path, api):
    for ip in ("192.168.1.4", "127.0.0.2", "::ffff:127.0.0.1"):
        assert api("status", address=ip).code == 403
    assert api("status", address="::1").code == 200
    handler = Handler(SimpleNamespace(L=SimpleNamespace(root=tmp_path / "no-kit")))
    assert api_vault.handle(handler, "/api/vault/status", {})
    assert (handler.code, handler.result) == (404, {"error": "no kit"})
    assert api_vault.handle(handler, "/api/unrelated", {}) is False


def test_api_body_limits_methods_and_bad_json(api):
    assert api("create", "POST", {"passphrase": PASSPHRASE}).code == 200
    assert api("upload", "POST", headers={"Content-Length": str(module.MAX_FILE_SIZE + 1)}).code == 413
    assert api("upload", "POST", headers={"Content-Length": "-1"}).code == 400
    assert api("upload", "POST", headers={"Transfer-Encoding": "chunked"}).code == 411
    assert api("upload", "POST", body=b"a", headers={"Content-Length": "2"}, query={"name": ["x"]}).code == 400
    assert api("delete", "POST", body=b"not json").code == 400
    assert api("delete", "GET").code == 405
    assert api("lock", "GET").code == 405
    assert api("missing").code == 404


def test_api_corruption_does_not_append_json_after_headers(api):
    api("create", "POST", {"passphrase": PASSPHRASE})
    result = api("upload", "POST", body=b"a" * (CHUNK_SIZE + 10), query={"name": ["private.bin"]})
    item = result.result["item"]
    vault = result.svc._personal_vault
    path = vault.root / "files" / (item["id"] + ".enc")
    raw = bytearray(path.read_bytes())
    raw[-1] ^= 1
    path.write_bytes(raw)
    result = api("file/" + item["id"])
    assert result.code == 200
    assert result.close_connection
    assert result.result is None
    assert len(result.wfile.getvalue()) == CHUNK_SIZE


# --- Folders and 2FA backup ---
RFC_SHA1 = base64.b32encode(b"12345678901234567890").decode()
RFC_SHA256 = base64.b32encode(b"12345678901234567890123456789012").decode()


def upload(v, name, folder=None):
    import io
    return v.upload(io.BytesIO(b"x"), name, size=1, folder=folder)


def test_rfc_vectors():
    assert [otp.hotp(RFC_SHA1, c) for c in range(3)] == ["755224", "287082", "359152"]   # RFC 4226
    assert otp.totp(RFC_SHA1, 59, digits=8) == "94287082"                                  # RFC 6238
    assert otp.totp(RFC_SHA1, 1111111109, digits=8) == "07081804"
    assert otp.totp(RFC_SHA256, 59, digits=8, algorithm="SHA256") == "46119246"


def test_parse_uri_and_back():
    e = otp.parse_uri("otpauth://totp/GitHub:me%40mail.com?secret=jbsw y3dp ehpk 3pxp&issuer=GitHub&digits=6&period=30")
    assert (e["issuer"], e["account"], e["secret"], e["type"]) == ("GitHub", "me@mail.com", "JBSWY3DPEHPK3PXP", "totp")
    again = otp.parse_uri(otp.to_uri(e))
    assert {k: again[k] for k in ("issuer", "account", "secret", "digits", "period")} == \
           {k: e[k] for k in ("issuer", "account", "secret", "digits", "period")}
    for bad in ("otpauth://totp/x?secret=notbase32!", "otpauth://totp/x?secret=ABC", "https://x/?secret=JBSWY3DPEHPK3PXP",
                "otpauth://totp/x?secret=JBSWY3DPEHPK3PXP&digits=5", "otpauth://totp/x?secret=JBSWY3DPEHPK3PXP&algorithm=MD5"):
        with pytest.raises(ValueError):
            otp.parse_uri(bad)


def _pb(field, value):
    if isinstance(value, int):
        out, v = bytearray([field << 3]), value
        while True:
            out.append((v & 0x7F) | (0x80 if v > 0x7F else 0))
            v >>= 7
            if not v:
                return bytes(out)
    return bytes([field << 3 | 2, len(value)]) + value


def test_google_authenticator_transfer_and_text_import():
    account = _pb(1, b"12345678901234567890") + _pb(2, b"Example:alice") + _pb(3, b"Example") + _pb(4, 1) + _pb(5, 1) + _pb(6, 2)
    data = base64.b64encode(_pb(1, account) + _pb(2, 1)).decode()
    text = ("title,username,TOTP\nMail,bob,otpauth://totp/Mail:bob?secret=JBSWY3DPEHPK3PXP&issuer=Mail\n"
            f'"{{""totp"": ""otpauth-migration://offline?data={data}""}}"\nbroken otpauth://totp/x?secret=1\n')
    entries, bad = otp.parse_text(text)
    assert [(e["issuer"], e["account"]) for e in entries] == [("Mail", "bob"), ("Example", "alice")]
    assert entries[1]["secret"] == RFC_SHA1 and bad == 1


def test_folders_move_rename_and_delete_keeps_files(vault):
    docs = vault.create_folder("Documents")
    ids = vault.create_folder("IDs", docs["id"])
    a = upload(vault, "passport.pdf", ids["id"])
    b = upload(vault, "loose.txt")
    assert a["folder"] == ids["id"] and b["folder"] is None
    vault.move_items([b["id"]], docs["id"])
    vault.rename_item(b["id"], "notes.txt")
    vault.rename_folder(ids["id"], "Identity")
    with pytest.raises(ValueError):
        vault.move_folder(docs["id"], ids["id"])                 # into its own child
    with pytest.raises(KeyError):
        vault.move_items([a["id"]], "0123456789abcdef")          # unknown folder
    with pytest.raises(ValueError):
        vault.create_folder("bad\nname")
    vault.delete_folder(docs["id"])                              # contents move up, nothing is lost
    items = {i["name"]: i["folder"] for i in vault.items()}
    assert items == {"passport.pdf": ids["id"], "notes.txt": None}
    assert vault.folders() == [{"id": ids["id"], "name": "Identity", "parent": None}]


def test_otp_storage_codes_duplicates_and_restart(vault, tmp_path):
    added = vault.otp_add([{"secret": RFC_SHA1, "issuer": "Bank", "account": "me"},
                           {"secret": RFC_SHA1, "issuer": "bank", "account": "ME"},
                           {"type": "hotp", "secret": "JBSWY3DPEHPK3PXP", "issuer": "Old token"}])
    assert added == (2, 1)
    listed = vault.otp_list(now=59)
    assert "secret" not in json.dumps(listed)                    # list views never carry secrets
    totp_entry = next(e for e in listed if e["type"] == "totp")
    assert (totp_entry["code"], totp_entry["remaining"]) == ("287082", 1)
    hotp_entry = next(e for e in listed if e["type"] == "hotp")
    first, second = vault.otp_hotp_next(hotp_entry["id"]), vault.otp_hotp_next(hotp_entry["id"])
    assert first != second
    vault.otp_update(totp_entry["id"], {"note": "backup codes in drawer", "secret": "IGNORED"})
    exported = vault.otp_secret()
    assert exported[0]["secret"] == RFC_SHA1 and exported[0]["uri"].startswith("otpauth://totp/Bank:me?")
    raw = (tmp_path / "vault" / "index.enc").read_bytes()
    assert RFC_SHA1.encode() not in raw and b"Bank" not in raw  # encrypted at rest
    vault.lock()
    vault.unlock(PASSPHRASE)
    assert [e["note"] for e in vault.otp_list() if e["type"] == "totp"] == ["backup codes in drawer"]
    vault.otp_delete(totp_entry["id"])
    assert len(vault.otp_list()) == 1


def test_old_vault_without_folders_or_otp_still_opens(vault, tmp_path):
    index = {"items": [], "contacts": []}
    vault._save_index(index)
    vault.lock()
    vault.unlock(PASSPHRASE)
    assert vault.folders() == [] and vault.otp_list() == []
    assert vault.create_folder("New")["name"] == "New"


def test_api_folders_and_otp(api):
    api("create", "POST", {"passphrase": PASSPHRASE})
    folder = api("folder-create", "POST", {"name": "Health"}).result["folder"]
    item = api("upload", "POST", body=b"data", query={"name": ["x.pdf"], "folder": [folder["id"]]}).result["item"]
    listing = api("items").result
    assert listing["folders"] == [folder] and listing["items"][0]["folder"] == folder["id"]
    assert api("move", "POST", {"ids": [item["id"]], "folder": None}).code == 200
    assert api("rename", "POST", {"id": item["id"], "name": "y.pdf"}).code == 200
    assert api("folder-delete", "POST", {"id": folder["id"]}).code == 200
    assert api("otp-add", "POST", {"text": "nothing here"}).code == 400
    added = api("otp-add", "POST", {"text": "otpauth://totp/A:b?secret=JBSWY3DPEHPK3PXP\notpauth://totp/x?secret=1"}).result
    assert added == {"added": 1, "duplicates": 0, "unreadable": 1}
    assert api("otp-add", "POST", {"entry": {"secret": RFC_SHA1, "issuer": "Manual"}}).result["added"] == 1
    accounts = api("otp").result["accounts"]
    assert len(accounts) == 2 and all(len(a["code"]) == 6 for a in accounts)
    assert api("otp-secret", "GET").code == 405                  # secrets only via POST
    assert api("otp-secret", "POST", {"id": accounts[0]["id"]}).result["accounts"][0]["secret"] == "JBSWY3DPEHPK3PXP"
    assert api("otp-delete", "POST", {"id": accounts[0]["id"]}).code == 200
    api("lock", "POST", {})
    assert api("otp").code == 423


def test_otp_keepassxc_csv_export():
    """KeePassXC: Database → Export → CSV puts an otpauth:// link in the TOTP column."""
    from survival import otp
    csv = ('"Group","Title","Username","Password","URL","Notes","TOTP","Icon","Last Modified","Created"\n'
           '"Passwords","GitHub","me","hunter2","","","otpauth://totp/GitHub:me?secret=JBSWY3DPEHPK3PXP&period=30'
           '&digits=6&issuer=GitHub","0","2026-12-05T12:50:16Z","2026-12-05T12:50:16Z"\n'
           '"Passwords","Mail","me","pw","","","","0","2026-12-05T12:50:16Z","2026-12-05T12:50:16Z"\n')
    entries, bad = otp.parse_text(csv)
    assert bad == 0 and len(entries) == 1
    assert entries[0]["issuer"] == "GitHub" and entries[0]["secret"] == "JBSWY3DPEHPK3PXP"
    assert "hunter2" not in repr(entries)


def _apple_contacts(tmp_path):
    """A tiny Apple-style AddressBook-v22.abcddb whose rows exist only in the -wal journal."""
    import sqlite3
    path = tmp_path / "AddressBook-v22.abcddb"
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA wal_autocheckpoint=0")
    conn.executescript("""
        CREATE TABLE ZABCDRECORD (Z_PK INTEGER PRIMARY KEY, ZFIRSTNAME, ZMIDDLENAME, ZLASTNAME, ZORGANIZATION, ZNICKNAME);
        CREATE TABLE ZABCDPHONENUMBER (Z_PK INTEGER PRIMARY KEY, ZOWNER, ZFULLNUMBER, ZLABEL, ZISPRIMARY, ZORDERINGINDEX);
        CREATE TABLE ZABCDNOTE (Z_PK INTEGER PRIMARY KEY, ZCONTACT, ZTEXT);""")
    db = path.read_bytes()   # schema only reached the WAL; the main file may be empty
    conn.executescript("""
        INSERT INTO ZABCDRECORD VALUES (1, 'Ana', NULL, 'Silva', NULL, NULL), (2, NULL, NULL, NULL, 'Clínica Sul', NULL),
                                       (3, 'No', NULL, 'Phone', NULL, NULL), (4, NULL, NULL, NULL, NULL, NULL);
        INSERT INTO ZABCDPHONENUMBER VALUES (1, 1, '+55 11 3333-0000', '_$!<Home>!$_', 0, 0),
                                            (2, 1, '+55 11 99999-0000', '_$!<Mobile>!$_', 0, 1),
                                            (3, 2, '(11) 4000-1000', '_$!<Work>!$_', 1, 0);
        INSERT INTO ZABCDNOTE VALUES (1, 1, 'Sister');""")
    files = path.read_bytes(), (tmp_path / "AddressBook-v22.abcddb-wal").read_bytes()
    conn.close()
    return files


def test_abbu_reads_database_with_its_journal(tmp_path):
    from survival import abbu
    db, wal = _apple_contacts(tmp_path)
    assert len(wal) > 32
    contacts = {c["name"]: c for c in abbu.read_contacts(db, wal)}
    assert set(contacts) == {"Ana Silva", "Clínica Sul"}           # no phone → skipped
    assert contacts["Ana Silva"]["phone"] == "+55 11 99999-0000"   # mobile first
    assert contacts["Ana Silva"]["note"] == "Sister\n+ +55 11 3333-0000"
    assert contacts["Clínica Sul"]["phone"] == "(11) 4000-1000"
    with pytest.raises(ValueError):
        abbu.read_contacts(b"not sqlite", b"")
    with pytest.raises(ValueError):
        abbu.read_contacts(db, b"")   # without the journal there are no tables yet


def test_api_import_abbu_dedupes(tmp_path, api):
    db, wal = _apple_contacts(tmp_path)
    assert api("create", "POST", {"passphrase": PASSPHRASE}).code == 200
    first = api("import-abbu", "POST", body=db + wal, query={"db": [str(len(db))]})
    assert first.code == 200 and first.result["added"] == 2
    again = api("import-abbu", "POST", body=db + wal, query={"db": [str(len(db))]})
    assert again.result["added"] == 0
    assert len(api("contacts").result["contacts"]) == 2
    assert api("import-abbu", "POST", body=db + wal, query={"db": ["0"]}).code == 400
