"""HTTP server on 127.0.0.1:8765 – serves the UI, proxies the local services, small JSON API.

    /                    app/ui/*  (static, with HTTP Range support – needed for .pmtiles later)
    /llm/*               → llama-server  :8081  (streams SSE)
    /kiwix/*             → kiwix-serve   :8090  (kiwix sends no CORS headers, so always proxy)
    /valhalla/*          → valhalla_service :8002 (raw)
    /api/status          services + model state
    /api/model   POST    {"size": "small"|"medium"}
    /api/route           ?from=lat,lon&to=lat,lon&mode=foot|bike|car&lang=pt-BR → simplified route
    /api/emergency       local emergency numbers for the configured country
    /api/restart  POST   stop everything and start the app again (needs the launcher's loop or re-exec)
    /api/stop     POST   stop the background programs and the app (the start scripts don't loop on this)
    /api/service/restart POST {"name": "library"|"routes"|"ai"} → restart one background program
    /data/services.json  maps/services.json
    /data/map.pmtiles    maps/map.pmtiles (vector tiles, Range requests)
    /data/map-assets/*   maps/map-assets/ (map fonts and icons)
Private files (vault, 2fa.kdbx, documents) are never served from here.
Any request that changes something (not GET/HEAD/OPTIONS) must come from this app's own page: other
websites open in the same browser can send POSTs to localhost, so Origin / Sec-Fetch-Site are checked.
"""
from __future__ import annotations

import http.client
import json
import mimetypes
import re
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import config as cfgmod
from . import routing
from .services import KIWIX_PORT, LLM_PORT, ROUTE_PORT, Services

UI_PORT = 8765
UI_DIR = Path(__file__).resolve().parent.parent / "ui"
HOP = {"connection", "content-length", "host", "transfer-encoding", "upgrade", "expect", "keep-alive",
       "te", "trailer", "proxy-connection", "http2-settings"}
PROXIES = {"/llm": LLM_PORT, "/kiwix": KIWIX_PORT, "/valhalla": ROUTE_PORT}
mimetypes.add_type("application/vnd.pmtiles", ".pmtiles")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("application/x-protobuf", ".pbf")


def proxied_location(v: str, port: int, prefix: str) -> str:
    """Redirects from a background program point at its own root (kiwix-serve: /content/<book>/ →
    /content/<book>/home). Keep them inside our proxy prefix, or the browser lands on a 404."""
    for origin in (f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
        if v.startswith(origin):
            v = v[len(origin):] or "/"
    if prefix and v.startswith("/") and not v.startswith("//") and not v.startswith(prefix + "/"):
        v = prefix + v
    return v


class Handler(BaseHTTPRequestHandler):
    server_version = "SurvivalDrive/0.1"
    svc: Services            # set by make_server
    ui_dir: Path = UI_DIR

    def log_message(self, fmt, *args):   # keep the console quiet; errors still go to stderr
        pass

    # ------------------------------------------------------------------ dispatch
    def do_GET(self): self.route()
    def do_POST(self): self.route()
    def do_HEAD(self): self.route()
    def do_OPTIONS(self): self.route()

    def cross_site(self) -> bool:
        """True if a browser sent this from another site (or a sandboxed/opaque page)."""
        site = self.headers.get("Sec-Fetch-Site")
        if site and site not in ("same-origin", "none"):
            return True
        origin = self.headers.get("Origin")
        return origin is not None and origin != f"http://{self.headers.get('Host', '')}"

    def route(self):
        u = urllib.parse.urlsplit(self.path)
        path = u.path
        if self.command not in ("GET", "HEAD", "OPTIONS") and self.cross_site():
            return self.json(403, {"error": "requests from other websites are not allowed"})
        try:
            for prefix, port in PROXIES.items():
                if path == prefix or path.startswith(prefix + "/"):
                    return self.proxy(port, path[len(prefix):] or "/", u.query, prefix)
            if path == "/api/status":
                ver = UI_DIR.parent / "VERSION"
                return self.json(200, {**self.svc.status(), "config": cfgmod.public(self.svc.L),
                                       "app_version": ver.read_text().strip() if ver.is_file() else "dev"})
            if path == "/api/model" and self.command == "POST":
                body = self.body_json()
                size = "medium" if body.get("size") == "medium" else "small"
                threading.Thread(target=self.svc.start_model, args=(size,), daemon=True).start()
                return self.json(200, {"ok": True, "size": size})
            if path == "/api/restart" and self.command == "POST":
                restart = getattr(self.svc, "on_restart", None)
                if not restart:
                    return self.json(501, {"error": "restart is not available here"})
                self.json(200, {"ok": True})
                threading.Timer(0.3, restart).start()   # let the reply reach the page first
                return
            if path == "/api/stop" and self.command == "POST":
                stop = getattr(self.svc, "on_stop", None)
                if not stop:
                    return self.json(501, {"error": "stop is not available here"})
                self.json(200, {"ok": True})
                threading.Timer(0.3, stop).start()   # let the reply reach the page first
                return
            if path == "/api/service/restart" and self.command == "POST":
                name = self.body_json().get("name")
                if name not in ("library", "routes", "ai"):
                    return self.json(400, {"error": "unknown service"})
                threading.Thread(target=self.svc.restart_service, args=(name,), daemon=True).start()
                return self.json(200, {"ok": True, "name": name})
            if path == "/api/route":
                return self.api_route(urllib.parse.parse_qs(u.query))
            if path == "/api/emergency":
                return self.api_emergency(urllib.parse.parse_qs(u.query))
            if path == "/data/guides.json":
                return self.file(UI_DIR.parent / "data" / "guides.json")
            if path == "/api/printkit" and self.command == "POST":
                return self.api_printkit(self.body_json())
            if path == "/data/services.json":
                return self.file(self.svc.L.services_json)
            if path == "/data/map.pmtiles":
                return self.file(self.svc.L.maps / "map.pmtiles")
            if path.startswith("/data/map-assets/"):
                root = (self.svc.L.maps / "map-assets").resolve()
                f = (root / urllib.parse.unquote(path[len("/data/map-assets/"):])).resolve()
                if root not in f.parents:
                    return self.json(404, {"error": "not found"})
                return self.file(f)
            # Feature modules own their endpoints: def handle(handler, path, query) -> bool.
            for mod in ("api_vault", "api_cards"):
                if path.startswith(("/api/vault", "/api/cards")):
                    try:
                        handler_mod = __import__(f"survival.{mod}", fromlist=["handle"])
                    except ImportError:
                        continue
                    if handler_mod.handle(self, path, urllib.parse.parse_qs(u.query)):
                        return
            if path in ("/diagnostics", "/api/diagnostics"):
                from . import diagnostics
                data = diagnostics.collect(self.svc.L, _setup, self.svc)
                text = diagnostics.render(data)
                if path == "/diagnostics":
                    return self.text(200, text)
                return self.json(200, {"text": text, "data": json.loads(diagnostics._redact(json.dumps(data)))})
            if path.startswith("/api/setup/") or path == "/api/update":
                return self.api_setup(path, urllib.parse.parse_qs(u.query))
            if path == "/setup" or (path == "/" and not self.is_kit()):
                return self.file(self.ui_dir / "setup.html")
            return self.static(path)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:  # noqa: BLE001 – report anything to the page
            try:
                self.json(502, {"error": str(e)})
            except Exception:
                pass

    # ------------------------------------------------------------------ API
    def api_printkit(self, body: dict):
        """The paper kit PDF. Contacts come from the vault only if it's unlocked (ones with a Relation)."""
        from . import printkit
        conf = cfgmod.load(self.svc.L)
        parts = [p for p in body.get("parts") or printkit.PARTS if p in printkit.PARTS]
        home = body.get("home")
        if not (isinstance(home, dict) and all(isinstance(home.get(k), (int, float)) for k in ("lat", "lon"))
                and abs(home["lat"]) <= 90 and abs(home["lon"]) <= 180):
            home = None
        contacts = []
        if "contacts" in parts:
            try:
                from .api_vault import _vault
                contacts = [c for c in _vault(self).contacts() if str(c.get("relation", "")).strip()][:60]
            except Exception:   # noqa: BLE001 – locked, missing or damaged vault: the page has blank lines instead
                contacts = []
        pdf = printkit.build_bytes(lang=str(body.get("lang") or "en")[:2], paper=body.get("paper") or "A4", parts=parts,
                                   country=conf.get("country", ""), place=conf.get("place", {}).get("display_name", "")
                                   if isinstance(conf.get("place"), dict) else str(conf.get("place") or ""),
                                   home=home, services_json=self.svc.L.services_json, contacts=contacts)
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Content-Length", str(len(pdf)))
        self.send_header("Content-Disposition", 'inline; filename="survival-kit.pdf"')
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(pdf)

    def api_route(self, q: dict):
        def pt(name):
            m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*", (q.get(name) or [""])[0])
            if not m:
                raise ValueError(f"'{name}' must be lat,lon")
            return {"lat": float(m[1]), "lon": float(m[2])}
        try:
            a, b = pt("from"), pt("to")
        except ValueError as e:
            return self.json(400, {"error": str(e)})
        mode = (q.get("mode") or ["car"])[0]
        lang = (q.get("lang") or [cfgmod.load(self.svc.L).get("locale", "en-US")])[0]
        body = json.dumps(routing.request(a, b, mode, lang)).encode()
        try:
            c = http.client.HTTPConnection("127.0.0.1", ROUTE_PORT, timeout=60)
            c.request("POST", "/route", body, {"Content-Type": "application/json"})
            r = c.getresponse()
            data = json.loads(r.read() or b"{}")
        except OSError:
            return self.json(503, {"error": "route planner is not running yet"})
        if r.status != 200 or "trip" not in data:
            return self.json(404 if r.status == 400 else 502, {"error": data.get("error", "No route found"), "code": data.get("error_code")})
        return self.json(200, {"mode": mode, **routing.simplify(data)})

    def api_emergency(self, q: dict):
        try:
            from . import emergency
        except ImportError:
            return self.json(404, {"error": "emergency numbers module not installed"})
        conf = cfgmod.load(self.svc.L)
        cc = (q.get("country") or [conf.get("country") or ""])[0]
        lang = (q.get("lang") or [conf.get("lang") or "en"])[0]
        if not cc:
            return self.json(404, {"error": "no country configured – run the setup wizard"})
        return self.json(200, {"country": cc.upper(), "lang": lang, "numbers": emergency.flat_list(cc, lang),
                               "raw": emergency.numbers_for(cc)})

    # ------------------------------------------------------------------ setup wizard + update
    def is_kit(self) -> bool:
        L = self.svc.L
        return L.config.is_file() or L.services_json.is_file() or (L.root / "ai").is_dir()

    def api_setup(self, path: str, q: dict):
        from . import drives, geo
        setup = get_setup()
        action = path.rsplit("/", 1)[1]
        try:
            if action == "geocode":
                text = (q.get("q") or [""])[0].strip()
                if len(text) < 2:
                    return self.json(400, {"error": "type a city or town"})
                return self.json(200, {"results": geo.geocode(text, (q.get("lang") or ["en"])[0])})
            if action == "drives":
                # Boot partitions (ours or Ventoy's) aren't places to put the kit.
                hidden = {"LINUXBOOT", "VTOYEFI"}
                return self.json(200, {"drives": [d for d in drives.list_drives() if d["label"].upper() not in hidden]})
            if action == "progress":
                return self.json(200, setup.progress())
            if action == "plan-progress":   # polled by the page while POST /plan is still working
                return self.json(200, setup.plan_progress)
            if action == "drive-contents":
                from . import erase
                mount = (q.get("mount") or [""])[0]
                ok, why = erase.eligible(mount)
                return self.json(200, {**erase.contents(mount), "erasable": ok, "reason": why})
            if self.command != "POST":
                return self.json(405, {"error": "POST required"})
            body = self.body_json()
            if action == "plan":
                if not isinstance(body.get("place"), dict) or "bbox" not in body["place"]:
                    return self.json(400, {"error": "place (a geocode result) is required"})
                try:
                    return self.json(200, setup.plan(body["place"], body.get("lang"),
                                                     self.headers.get("Accept-Language", "")))
                finally:
                    setup.plan_progress["running"] = False
            if action == "check":
                return self.json(200, setup.check(body.get("mount", ""), list(body.get("items") or [])))
            if action == "start":
                setup.start(body.get("mount", ""), list(body.get("items") or []), body.get("place"), body.get("lang"))
                return self.json(200, {"ok": True})
            if action == "erase":
                # Opt-in only: the page makes the person type the drive's name, which we check again here.
                from . import erase
                if setup.running():
                    return self.json(409, {"error": "A download is running on a drive"})
                try:
                    return self.json(200, erase.erase(body.get("mount", ""), body.get("confirm", ""), body.get("label"),
                                                         bool(body.get("bootable"))))
                except PermissionError as e:
                    return self.json(403, {"error": str(e)})
            if action == "open-kit":
                # Setup ran from the computer; "Open the app now" switches this app to the finished kit.
                kit = getattr(setup, "kit", None)
                if not kit and body.get("mount"):   # app restarted since the job: the page says which drive
                    from .setup import kit_for
                    kit = kit_for(body["mount"])
                if not kit or not (Path(kit) / "config.json").is_file():
                    return self.json(404, {"error": "No finished kit to open"})
                if setup.running():
                    return self.json(409, {"error": "The download is still running"})
                if Path(kit).resolve() != self.svc.L.root.resolve():
                    self.svc.switch_root(Path(kit))
                return self.json(200, {"ok": True})
            if action == "cancel":
                setup.cancel()
                return self.json(200, {"ok": True})
            if action == "update":
                if not self.svc.L.config.is_file():
                    return self.json(400, {"error": "this drive has no config.json – run the setup wizard"})
                svc = self.svc
                if setup.running():
                    return self.json(409, {"error": "A download is already running"})
                svc.stop_all()     # Windows locks open files; also frees the model/zims being replaced
                try:
                    setup.update(svc.L.root)
                except Exception:
                    threading.Thread(target=svc.start_all, daemon=True).start()
                    raise

                def restart():
                    if setup.engine:
                        setup.engine.wait()
                    svc.start_all()
                threading.Thread(target=restart, daemon=True).start()
                return self.json(200, {"ok": True})
            return self.json(404, {"error": "unknown setup action"})
        except RuntimeError as e:
            return self.json(409, {"error": str(e)})
        except OSError as e:
            return self.json(502, {"error": f"network or disk error: {e}"})

    # ------------------------------------------------------------------ proxy
    def proxy(self, port: int, rest: str, query: str, prefix: str = ""):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else None
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
        try:
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=600)
            c.request(self.command, rest + ("?" + query if query else ""), body, headers)
            r = c.getresponse()
        except OSError:
            return self.json(503, {"error": f"service on port {port} is not running yet"})
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in HOP:
                if k.lower() == "location":
                    v = proxied_location(v, port, prefix)
                self.send_header(k, v)
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command == "HEAD":
            return
        while True:   # stream (the AI answer arrives word by word as SSE)
            chunk = r.read1(8192) if hasattr(r, "read1") else r.read(8192)
            if not chunk:
                break
            self.wfile.write(chunk)
            self.wfile.flush()

    # ------------------------------------------------------------------ files
    def static(self, raw: str):
        p = urllib.parse.unquote(raw)
        if p.endswith("/"):
            p += "index.html"
        root = self.ui_dir.resolve()
        f = (root / p.lstrip("/")).resolve()
        if root not in f.parents and f != root:
            return self.json(404, {"error": "not found"})
        return self.file(f)

    def file(self, f: Path):
        if not f.is_file():
            return self.json(404, {"error": "not found"})
        size = f.stat().st_size
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/json", "text/javascript"):
            ctype += "; charset=utf-8"
        start, end, status = 0, size - 1, 200
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "").strip())
        if m and size:
            if m[1] == "":                      # suffix range: last N bytes
                start = max(0, size - int(m[2] or 0))
            else:
                start = int(m[1])
                end = min(int(m[2]), size - 1) if m[2] else size - 1
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            status = 206
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-cache")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(f, "rb") as fh:
            fh.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = fh.read(min(1 << 20, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)

    # ------------------------------------------------------------------ helpers
    def body_json(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}") if n else {}
        except ValueError:
            return {}

    def text(self, code: int, body: str):
        b = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(b)

    def json(self, code: int, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(b)


_setup = None


def get_setup():
    """One Setup (download job) per app process, created on first use."""
    global _setup
    if _setup is None:
        from .setup import Setup
        _setup = Setup()
    return _setup


def make_server(svc: Services, port: int = UI_PORT, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {"svc": svc})
    srv = ThreadingHTTPServer((host, port), handler)
    srv.daemon_threads = True
    return srv
