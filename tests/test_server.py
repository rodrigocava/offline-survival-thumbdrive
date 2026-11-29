import http.client
import json
import socket
import threading

import pytest

from survival import routing
from survival.platform_info import Layout
from survival.server import make_server
from survival.services import Services


def test_polyline6_decodes_google_example_at_precision_6():
    # Google's documented example string; at precision 6 every value is 10x smaller.
    pts = routing.decode_polyline6("_p~iF~ps|U_ulLnnqC_mqNvxq`@")
    assert pts == [[3.85, -12.02], [4.07, -12.095], [4.3252, -12.6453]]


def test_simplify_valhalla_answer():
    ans = {"trip": {"summary": {"length": 2.976, "time": 2130.4},
                    "legs": [{"shape": "_p~iF~ps|U", "maneuvers": [
                        {"instruction": "Caminhe para nordeste.", "length": 0.05},
                        {"instruction": "Vire à esquerda.", "length": 1.2}]}]}}
    s = routing.simplify(ans)
    assert s["distance_m"] == 2976 and s["time_s"] == 2130
    assert s["steps"][1] == {"text": "Vire à esquerda.", "distance_m": 1200}
    assert s["shape"] == [[3.85, -12.02]]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture()
def app(tmp_path):
    (tmp_path / "maps").mkdir()
    (tmp_path / "maps" / "services.json").write_bytes(b"0123456789" * 10)
    (tmp_path / "secret.txt").write_text("private")
    port = free_port()
    srv = make_server(Services(Layout(tmp_path)), port)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield port
    srv.shutdown()
    srv.server_close()


def get(port, path, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request("GET", path, headers=headers or {})
    r = c.getresponse()
    return r, r.read()


def test_status_and_ui(app):
    r, body = get(app, "/api/status")
    assert r.status == 200 and json.loads(body)["data"] is True
    r, body = get(app, "/")
    assert r.status == 200 and b"<html" in body.lower()


def test_range_requests(app):
    r, body = get(app, "/data/services.json", {"Range": "bytes=10-19"})
    assert r.status == 206 and body == b"0123456789"
    assert r.getheader("Content-Range") == "bytes 10-19/100"
    r, body = get(app, "/data/services.json", {"Range": "bytes=-5"})
    assert r.status == 206 and body == b"56789"
    r, _ = get(app, "/data/services.json", {"Range": "bytes=500-"})
    assert r.status == 416


def test_no_path_traversal(app):
    for p in ("/../secret.txt", "/%2e%2e/secret.txt", "/..%2fsecret.txt", "/../../app/app.py"):
        r, body = get(app, p)
        assert r.status == 404 and b"private" not in body


def test_route_validation_and_backend_down(app):
    r, body = get(app, "/api/route?from=abc&to=1,2")
    assert r.status == 400
    r, body = get(app, "/llm/health")
    assert r.status in (200, 503)   # 503 unless a real llama-server happens to run on :8081


def test_valhalla_language_falls_back_to_bare_language():
    assert routing.language("pt-BR") == "pt-BR"
    assert routing.language("fr-LU") == "fr"      # not a Valhalla locale → "fr" still gives French
    assert routing.language("pt_PT") == "pt-PT"
    assert routing.language(None) == "en-US"
