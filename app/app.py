#!/usr/bin/env python3
"""Survival drive app – run from the drive:  python app/app.py  → http://localhost:8765

    --root DIR      kit folder on the drive (default: the folder that contains app/)
    --port N        UI port (default 8765)
    --model SIZE    small | medium (default: by RAM)
    --no-start      only serve the page + proxy (testing with mock backends)
    --no-browser    don't open the browser
"""
from __future__ import annotations

import argparse
import signal
import sys
import threading
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from survival.platform_info import Layout, plat, ram_gb  # noqa: E402
from survival.server import UI_PORT, make_server  # noqa: E402
from survival.services import LLM_PORT, Services, is_up, log  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    ap.add_argument("--port", type=int, default=UI_PORT)
    ap.add_argument("--model", choices=("small", "medium"))
    ap.add_argument("--no-start", action="store_true")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)

    L = Layout(a.root.resolve())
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
