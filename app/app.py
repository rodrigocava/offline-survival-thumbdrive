#!/usr/bin/env python3
"""Survival drive app – run from the drive:  python app/app.py  → http://localhost:8765

    --root DIR      kit folder on the drive (default: the folder that contains app/)
    --port N        UI port (default 8765)
    --model SIZE    small | medium (default: by RAM)
    --no-start      only serve the page + proxy (testing with mock backends)
    --no-browser    don't open the browser

    python app/app.py status [--root DIR] [--port N]
                    print diagnostics: from the running app if there is one (live progress),
                    else read straight from the kit folder. Paste it into an AI assistant for help.
"""
from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from survival.platform_info import Layout, plat, ram_gb  # noqa: E402
from survival.server import UI_PORT, make_server  # noqa: E402
from survival.services import LLM_PORT, Services, is_up, log  # noqa: E402


def status(argv) -> int:
    ap = argparse.ArgumentParser(prog="app.py status")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    ap.add_argument("--port", type=int, default=UI_PORT)
    a = ap.parse_args(argv)
    import urllib.request
    try:   # a running app knows the live job
        with urllib.request.urlopen(f"http://127.0.0.1:{a.port}/diagnostics", timeout=5) as r:
            sys.stdout.write(r.read().decode("utf-8"))
            return 0
    except OSError:
        pass
    root = a.root.resolve()
    if not (root / "config.json").is_file():
        # Not a kit: ask a running (older) app which drive it is working on, and read that kit's files.
        try:
            import json
            with urllib.request.urlopen(f"http://127.0.0.1:{a.port}/api/setup/progress", timeout=5) as r:
                kit = json.load(r).get("kit")
            if kit:
                root = Path(kit)
        except (OSError, ValueError):
            pass
    from survival import diagnostics
    sys.stdout.write(diagnostics.render(diagnostics.collect(Layout(root))))
    return 0


RESTART_CODE = 75   # the start scripts run the app again when it exits with this


def relaunch(argv: list[str]) -> int:
    """Start the app again after the restart button. The start scripts loop on RESTART_CODE; run any
    other way, replace this process (macOS/Linux) or start a new one and exit (Windows)."""
    if os.environ.get("SURVIVAL_LOOP") == "1":
        return RESTART_CODE
    args = [a for a in argv if a != "--no-browser"] + ["--no-browser"]   # the open page reconnects by itself
    cmd = [sys.executable, str(Path(__file__).resolve()), *args]
    sys.stdout.flush()
    sys.stderr.flush()
    if os.name == "nt":
        subprocess.Popen(cmd)
        return 0
    os.execv(sys.executable, cmd)
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["status"]:
        return status(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    ap.add_argument("--port", type=int, default=UI_PORT)
    ap.add_argument("--model", choices=("small", "medium"))
    ap.add_argument("--no-start", action="store_true")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)

    L = Layout(a.root.resolve())
    # Log file for helpers/diagnostics: the kit's logs/ when this is a kit, else the setup cache.
    from survival import services as svcmod
    from survival.setup import cache_dir
    svcmod.LOG_FILE = (L.logs if (L.root / "config.json").is_file() else cache_dir()) / "app.log"
    svc = Services(L)
    try:
        srv = make_server(svc, a.port)
    except OSError:
        url = f"http://localhost:{a.port}"
        log(f"Port {a.port} is busy – the app is probably already running: {url}")
        if not a.no_browser:
            webbrowser.open(url)
        return 1
    url = f"http://localhost:{a.port}"
    log(f"Survival drive: {url}   (root: {L.root}, {plat()}, RAM {ram_gb()} GB)  – Ctrl+C to stop")

    def shutdown(*_):
        log("Stopping…")
        threading.Thread(target=srv.shutdown, daemon=True).start()
    signal.signal(signal.SIGINT, shutdown)
    restart = threading.Event()

    def request_restart():
        log("Restarting…")
        restart.set()
        threading.Thread(target=srv.shutdown, daemon=True).start()
    svc.on_restart = request_restart

    def request_stop():
        log("Stopped from the page. You can close this window and eject the drive.")
        threading.Thread(target=srv.shutdown, daemon=True).start()
    svc.on_stop = request_stop
    signal.signal(signal.SIGTERM, shutdown)

    if a.no_start:
        svc.llm_state = "ready" if is_up(LLM_PORT) else "missing"
    else:
        threading.Thread(target=svc.start_all, args=(a.model,), daemon=True).start()
    if not a.no_browser:
        threading.Timer(0.8, webbrowser.open, args=(url,)).start()
    try:
        srv.serve_forever(poll_interval=0.5)
    finally:
        svc.stop_all()
        srv.server_close()
    return relaunch(argv) if restart.is_set() else 0


if __name__ == "__main__":
    sys.exit(main())
