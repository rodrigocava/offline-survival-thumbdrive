import http.client
import json
import socket
import threading

from survival import printkit
from survival.platform_info import Layout
from survival.server import make_server
from survival.services import Services

L3 = lambda s: {"en": s, "pt": s + " (pt)", "es": s + " (es)"}
GUIDES = {"version": 1, "sections": [
    {"id": "cpr", "kind": "guide", "icon": "❤️", "group": "now", "title": L3("CPR → now"), "intro": L3("Hands only"),
     "items": [{"id": "a", "text": L3("Push hard ≈ 5–6 cm")}, {"id": "b", "text": L3("Fast"), "note": L3("100–120/min")}],
     "warning": L3("Call first")},
    {"id": "water-store", "kind": "list", "icon": "💧", "group": "prepare", "title": L3("Water"), "intro": L3("Store"),
     "items": [{"id": "w", "text": L3("4 L per person per day")}]},
    {"id": "print", "kind": "tip", "icon": "🖨", "group": "keep", "title": L3("Print"), "intro": L3("Paper"),
     "items": [{"id": "p", "text": L3("Keep a copy")}]}]}


def _services(path):
    path.write_text(json.dumps({"fields": {"services": ["cat", "name", "lat", "lon", "address", "bairro", "phone", "flags"]},
                                "services": [["hospital", "Far", -23.70, -46.60, "", "", "", []],
                                             ["hospital", "Near", -23.551, -46.634, "Rua A", "Sé", "11 1234", ["24h"]],
                                             ["pharmacy", "Farmácia", -23.552, -46.633, "", "", "", []]]}), encoding="utf-8")
    return path


def test_safe_text_for_standard_fonts():
    assert printkit._safe("a → b ≈ c <x> & ❤️ São") == "a -&gt; b ~ c &lt;x&gt; &amp;  São"


def test_nearest_sorted_by_distance(tmp_path):
    near = printkit.nearest(_services(tmp_path / "s.json"), (-23.5506, -46.6334))
    assert [p["name"] for p in near["hospital"]] == ["Near", "Far"] and near["hospital"][0]["km"] < 1
    assert "pharmacy" in near and "police" not in near


def test_build_pdf_all_parts(tmp_path):
    g = tmp_path / "guides.json"
    g.write_text(json.dumps(GUIDES), encoding="utf-8")
    for lang in ("en", "pt", "es", "xx"):
        pdf = printkit.build_bytes(lang=lang, paper="letter" if lang == "es" else "A4", country="BR", place="São Paulo",
                                   home={"lat": -23.5506, "lon": -46.6334, "label": "Casa"}, services_json=_services(tmp_path / "s.json"),
                                   contacts=[{"name": "Ana", "relation": "Irmã", "phone": "+55 11 9", "note": ""}], guides_path=g)
        assert pdf.startswith(b"%PDF") and len(pdf) > 3000
    # no home, no contacts, no country: still a valid PDF with the blanks to fill in
    assert printkit.build_bytes(guides_path=g, parts=["numbers", "services", "contacts", "plan"]).startswith(b"%PDF")


def test_real_guides_file_builds():
    assert printkit.build_bytes(lang="pt", country="BR").startswith(b"%PDF")


def test_api_printkit(tmp_path):
    (tmp_path / "config.json").write_text(json.dumps({"country": "BR", "place": {"display_name": "São Paulo"}}))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = make_server(Services(Layout(tmp_path)), port)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        c.request("POST", "/api/printkit", body=json.dumps({"lang": "pt", "parts": ["numbers", "plan", "contacts"], "home": {"lat": 999, "lon": 0}}),
                  headers={"Content-Type": "application/json"})
        r = c.getresponse()
        assert r.status == 200 and r.getheader("Content-Type") == "application/pdf" and r.read().startswith(b"%PDF")
        c.request("GET", "/data/guides.json")
        r = c.getresponse()
        assert r.status == 200 and json.loads(r.read())["version"] == 1
    finally:
        srv.shutdown()
        srv.server_close()
