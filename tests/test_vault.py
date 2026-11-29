"""Offline crypto/storage tests and handler contract checks (no sockets)."""
import io
import json
import struct
from types import SimpleNamespace

import pytest
from cryptography.exceptions import InvalidTag

from survival import api_vault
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
                              "contacts": 0, "auto_lock_min": 15}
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
