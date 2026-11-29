import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from survival import api_cards


class FakeHandler:
    def __init__(self, root, body=None, *, raw=None, client="127.0.0.1", command="POST"):
        encoded = raw if raw is not None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.path = "/api/cards"
        self.command = command
        self.headers = {"Content-Length": str(len(encoded)), "Content-Type": "application/json"}
        self.rfile = io.BytesIO(encoded)
        self.wfile = io.BytesIO()
        self.client_address = (client, 12345)
        self.svc = SimpleNamespace(L=SimpleNamespace(root=root))
        self.response_headers = {}
        self.status = None
        self.error = None

    def json(self, code, obj):
        self.status = code
        self.error = obj
        self.wfile.write(json.dumps(obj).encode())

    def send_response(self, code):
        self.status = code

    def send_header(self, name, value):
        self.response_headers[name] = value

    def end_headers(self):
        pass


def request():
    return {"profiles": [{"name": "João Silva", "birth_date": "1985-04-12", "blood_type": "O+",
                          "allergies": "Penicilina", "medications": "", "conditions": "Asma",
                          "address": "São Paulo", "notes": "",
                          "contacts": [{"name": "Ana", "relation": "Irmã", "phone": "+55 11 99999-0000"}]}],
            "lang": "pt", "country": "US", "paper": "A4"}


@pytest.mark.parametrize("client,paper", [("127.0.0.1", "A4"), ("::1", "letter")])
def test_valid_request_streams_pdf_and_removes_temp_file(tmp_path, monkeypatch, client, paper):
    (tmp_path / "config.json").write_text('{"country":"BR"}', encoding="utf-8")
    data = request()
    data["paper"] = paper
    handler = FakeHandler(tmp_path, data, client=client)
    original = api_cards.cards.build_cards
    outputs = []

    def build(profiles, country, out, lang, paper_size):
        assert country == "BR"  # Kit configuration wins over the request country.
        assert profiles == data["profiles"] and lang == "pt" and paper_size == paper
        outputs.append(Path(out))
        return original(profiles, country, out, lang, paper_size)

    monkeypatch.setattr(api_cards.cards, "build_cards", build)
    assert api_cards.handle(handler, handler.path, {}) is True
    assert handler.status == 200
    assert handler.wfile.getvalue().startswith(b"%PDF-")
    assert handler.response_headers["Content-Type"] == "application/pdf"
    assert handler.response_headers["Content-Disposition"] == 'attachment; filename="emergency-cards.pdf"'
    assert handler.response_headers["Cache-Control"] == "no-store"
    assert int(handler.response_headers["Content-Length"]) == len(handler.wfile.getvalue())
    assert outputs and all(not output.exists() and not output.parent.exists() for output in outputs)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["config.json"]


@pytest.mark.parametrize("config", [None, "broken", "[]", "{}", '{"country":null}', '{"country":""}'])
def test_body_country_fallback(tmp_path, monkeypatch, config):
    if config is not None:
        (tmp_path / "config.json").write_text(config, encoding="utf-8")
    countries = []
    original = api_cards.cards.build_cards

    def build(profiles, country, out, lang, paper):
        countries.append(country)
        return original(profiles, country, out, lang, paper)

    monkeypatch.setattr(api_cards.cards, "build_cards", build)
    handler = FakeHandler(tmp_path, request())
    api_cards.handle(handler, handler.path, {})
    assert handler.status == 200 and countries == ["US"]


INVALID_BODIES = [
    None, [], "text", {}, {"profiles": []}, {"profiles": "person"},
    {"profiles": [{"name": "A"}] * 11}, {"profiles": [None]},
    {"profiles": [[]]}, {"profiles": [{}]}, {"profiles": [{"name": " \t\n"}]},
    {"profiles": [{"name": 123}]}, {"profiles": [{"name": "A" * 201}]},
    {"profiles": [{"name": "A", "notes": "X" * 201}]},
    {"profiles": [{"name": "A", "medications": ["X"]}]},
    {"profiles": [{"name": "A", "birth_date": None}]},
    {"profiles": [{"name": "A", "contacts": {}}]},
    {"profiles": [{"name": "A", "contacts": None}]},
    {"profiles": [{"name": "A", "contacts": [{}] * 7}]},
    {"profiles": [{"name": "A", "contacts": ["person"]}]},
    {"profiles": [{"name": "A", "contacts": [{"phone": 123}]}]},
    {"profiles": [{"name": "A", "contacts": [{"relation": "X" * 201}]}]},
    {"profiles": [{"name": "A", "contacts": [{"name": "X" * 201}]}]},
    {"profiles": [{"name": "A", "contacts": [{"phone": "X" * 201}]}]},
    {"profiles": [{"name": "A", "unexpected": {"nested": "data"}}]},
    {"profiles": [{"name": "A"}], "paper": "legal"},
    {"profiles": [{"name": "A"}], "paper": None},
    {"profiles": [{"name": "A"}], "lang": 123},
    {"profiles": [{"name": "A"}], "lang": "x" * 201},
    {"profiles": [{"name": "A"}], "country": ["BR"]},
    {"profiles": [{"name": "A"}], "country": "x" * 201},
]


@pytest.mark.parametrize("body", INVALID_BODIES)
def test_invalid_body_is_400(tmp_path, body):
    handler = FakeHandler(tmp_path, body)
    assert api_cards.handle(handler, handler.path, {}) is True
    assert handler.status == 400 and "error" in handler.error
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("raw", [b"", b"{", b"\xff", b'{"profiles": [}', b"[" * 2000])
def test_malformed_json_is_400(tmp_path, raw):
    handler = FakeHandler(tmp_path, raw=raw)
    api_cards.handle(handler, handler.path, {})
    assert handler.status == 400


@pytest.mark.parametrize("length", ["bad", "-1", "0", "1048577", "999"])
def test_invalid_or_truncated_length_is_400(tmp_path, length):
    handler = FakeHandler(tmp_path, request())
    handler.headers["Content-Length"] = length
    api_cards.handle(handler, handler.path, {})
    assert handler.status == 400


@pytest.mark.parametrize("client", ["192.168.1.5", "8.8.8.8", "::", "localhost", "127.0.0.2", "::ffff:127.0.0.1"])
def test_remote_clients_are_denied_before_reading_body(tmp_path, client):
    handler = FakeHandler(tmp_path, request(), client=client)
    assert api_cards.handle(handler, handler.path, {}) is True
    assert handler.status == 403 and handler.rfile.tell() == 0


def test_unrelated_path_is_not_handled(tmp_path):
    handler = FakeHandler(tmp_path, request())
    assert api_cards.handle(handler, "/api/cards/other", {}) is False
    assert handler.status is None and handler.rfile.tell() == 0


@pytest.mark.parametrize("method", ["GET", "HEAD", "OPTIONS"])
def test_non_post_is_not_a_download(tmp_path, method):
    handler = FakeHandler(tmp_path, request(), command=method)
    assert api_cards.handle(handler, handler.path, {}) is True
    assert handler.status == 405 and handler.rfile.tell() == 0


def test_maximum_profiles_contacts_and_strings(tmp_path):
    profile = {key: "é" * 200 for key in api_cards._FIELDS}
    profile["contacts"] = [{"name": "Ana", "relation": "Friend", "phone": "1" * 200}] * 6
    handler = FakeHandler(tmp_path, {"profiles": [profile] * 10})
    api_cards.handle(handler, handler.path, {})
    assert handler.status == 200 and handler.wfile.getvalue().startswith(b"%PDF-")


@pytest.mark.parametrize("failure", ["build", "stream"])
def test_temporary_pdf_removed_on_failure(tmp_path, monkeypatch, failure):
    outputs = []

    def build(profiles, country, out, lang, paper):
        output = Path(out)
        outputs.append(output)
        output.write_bytes(b"%PDF-private data")
        if failure == "build":
            raise RuntimeError("generation failed")

    class BrokenStream:
        def write(self, data):
            raise BrokenPipeError("client disconnected")

    handler = FakeHandler(tmp_path, request())
    if failure == "stream":
        handler.wfile = BrokenStream()
    monkeypatch.setattr(api_cards.cards, "build_cards", build)
    with pytest.raises(RuntimeError if failure == "build" else BrokenPipeError):
        api_cards.handle(handler, handler.path, {})
    assert outputs and all(not output.exists() and not output.parent.exists() for output in outputs)
