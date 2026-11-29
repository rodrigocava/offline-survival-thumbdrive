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


def test_open_app_switches_from_setup_to_the_finished_kit(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from survival import server as srvmod
    setup_root, kit = tmp_path / "cache", tmp_path / "SURVIVAL" / "SurvivalDrive"
    setup_root.mkdir()
    kit.mkdir(parents=True)
    (kit / "config.json").write_text("{}")
    monkeypatch.setattr(srvmod, "_setup", SimpleNamespace(kit=kit, running=lambda: False))
    svc = Services(Layout(setup_root))
    port = free_port()
    srv = make_server(svc, port)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        r, body = get(port, "/")
        assert b"setup" in body.lower()                      # no kit yet → the wizard
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        c.request("POST", "/api/setup/open-kit", "{}", {"Content-Type": "application/json"})
        assert c.getresponse().status == 200
        assert svc.L.root == kit
        r, body = get(port, "/")
        assert r.status == 200 and b"app.js" in body           # the app shell now
    finally:
        svc.stop_all()
        srv.shutdown()
        srv.server_close()


def test_proxy_keeps_redirects_inside_the_prefix():
    from survival.server import proxied_location
    assert proxied_location("/content/water/home", 8090, "/kiwix") == "/kiwix/content/water/home"
    assert proxied_location("http://127.0.0.1:8090/content/x", 8090, "/kiwix") == "/kiwix/content/x"
    assert proxied_location("/kiwix/content/x", 8090, "/kiwix") == "/kiwix/content/x"
    assert proxied_location("home", 8090, "/kiwix") == "home"                       # relative stays relative
    assert proxied_location("https://example.org/a", 8090, "/kiwix") == "https://example.org/a"


def test_map_tiles_and_assets(tmp_path):
    (tmp_path / "maps" / "map-assets" / "fonts" / "Noto Sans Regular").mkdir(parents=True)
    (tmp_path / "maps" / "map.pmtiles").write_bytes(b"PMTiles" + b"\0" * 100)
    (tmp_path / "maps" / "map-assets" / "fonts" / "Noto Sans Regular" / "0-255.pbf").write_bytes(b"glyphs")
    (tmp_path / "maps" / "secret.txt").write_text("private")
    port = free_port()
    srv = make_server(Services(Layout(tmp_path)), port)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        r, body = get(port, "/data/map.pmtiles", {"Range": "bytes=0-6"})
        assert r.status == 206 and body == b"PMTiles"
        r, body = get(port, "/data/map-assets/fonts/Noto%20Sans%20Regular/0-255.pbf")
        assert r.status == 200 and body == b"glyphs"
        for p in ("/data/map-assets/../secret.txt", "/data/map-assets/%2e%2e/secret.txt", "/data/map-assets/..%2fsecret.txt"):
            r, body = get(port, p)
            assert r.status == 404 and b"private" not in body
    finally:
        srv.shutdown()
        srv.server_close()
