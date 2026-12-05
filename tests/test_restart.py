"""Restart button: same-origin POSTs only, whole-app restart, one-service retry, start-script loop."""
import http.client
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import socket

import pytest

from survival.platform_info import Layout
from survival.server import make_server
from survival.services import Services


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def server(tmp_path):
    svc = Services(Layout(tmp_path))
    port = free_port()
    srv = make_server(svc, port)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield svc, port
    srv.shutdown()
    srv.server_close()


def post(port, path, body=b"{}", headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request("POST", path, body=body, headers={"Content-Type": "application/json", **(headers or {})})
    r = c.getresponse()
    return r.status, json.loads(r.read() or b"{}")


def test_cross_site_posts_are_refused(server):
    svc, port = server
    called = threading.Event()
    svc.on_restart = called.set
    for headers in ({"Origin": "https://evil.example"}, {"Sec-Fetch-Site": "cross-site"},
                    {"Sec-Fetch-Site": "same-site", "Origin": "http://localhost:3000"}, {"Origin": "null"}):
        assert post(port, "/api/restart", headers=headers)[0] == 403
        assert post(port, "/api/vault/lock", headers=headers)[0] == 403
    assert not called.wait(0.5)
    same = {"Origin": f"http://127.0.0.1:{port}", "Sec-Fetch-Site": "same-origin"}
    assert post(port, "/api/restart", headers=same) == (200, {"ok": True})
    assert called.wait(2)


def test_restart_without_launcher_hook_and_service_retry(server):
    svc, port = server
    assert post(port, "/api/restart")[0] == 501
    seen = []
    svc.restart_service = seen.append
    assert post(port, "/api/service/restart", json.dumps({"name": "nope"}).encode())[0] == 400
    assert post(port, "/api/service/restart", json.dumps({"name": "library"}).encode()) == (200, {"ok": True, "name": "library"})
    threading.Event().wait(0.3)
    assert seen == ["library"]
    with pytest.raises(ValueError):
        Services.restart_service(svc, "other")


def test_stop_endpoint(server):
    svc, port = server
    assert post(port, "/api/stop")[0] == 501
    called = threading.Event()
    svc.on_stop = called.set
    assert post(port, "/api/stop", headers={"Origin": "https://evil.example"})[0] == 403
    assert not called.wait(0.5)
    assert post(port, "/api/stop") == (200, {"ok": True})
    assert called.wait(2)


def test_app_stops_with_exit_code_0(tmp_path):
    """Stop from the page: the app exits 0, so the start scripts (which loop only on 75) end too."""
    port = free_port()
    p = subprocess.Popen([sys.executable, str(ROOT / "app" / "app.py"), "--root", str(tmp_path), "--port", str(port),
                          "--no-start", "--no-browser"], env={**os.environ, "SURVIVAL_LOOP": "1"},
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    for _ in range(100):
        try:
            if post(port, "/api/stop") == (200, {"ok": True}):
                break
        except OSError:
            threading.Event().wait(0.1)
    assert p.wait(15) == 0


def test_relaunch_returns_loop_code(monkeypatch):
    sys.path.insert(0, str(ROOT / "app"))
    import app as app_main
    monkeypatch.setenv("SURVIVAL_LOOP", "1")
    assert app_main.relaunch(["--root", "x"]) == app_main.RESTART_CODE == 75


@pytest.mark.skipif(os.name == "nt", reason="POSIX shell")
def test_start_script_loops_on_75(tmp_path):
    from survival.setup import write_launchers
    write_launchers(tmp_path)
    (tmp_path / "app").mkdir()
    # A fake app: exits 75 twice (restart), then 0; records its arguments each time.
    (tmp_path / "app" / "app.py").write_text(
        "import sys, os, pathlib\n"
        "log = pathlib.Path('runs.txt'); runs = log.read_text().splitlines() if log.exists() else []\n"
        "runs.append(' '.join(sys.argv[1:]) + '|' + os.environ.get('SURVIVAL_LOOP', ''))\n"
        "log.write_text('\\n'.join(runs))\n"
        "sys.exit(75 if len(runs) < 3 else 0)\n")
    for script in ("Start (Linux).sh", "Start (Mac).command"):
        (tmp_path / "runs.txt").unlink(missing_ok=True)
        env = {**os.environ, "PATH": f"{Path(sys.executable).parent}:{os.environ['PATH']}"}
        r = subprocess.run(["sh", str(tmp_path / script), "--port", "1"], env=env, timeout=30)
        assert r.returncode == 0
        assert (tmp_path / "runs.txt").read_text().splitlines() == [
            "--port 1|1", "--port 1 --no-browser|1", "--port 1 --no-browser|1"]
    bat = (tmp_path / "Start (Windows).bat").read_bytes().decode()
    assert "if errorlevel 75 if not errorlevel 76 (set EXTRA=--no-browser& goto run)" in bat and "\r\n" in bat
