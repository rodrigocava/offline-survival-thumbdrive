"""Start/stop the drive's background programs: library (kiwix-serve), AI (llama-server), routes (valhalla).

Each one is also runnable on its own (see the legacy start scripts); the app only adds convenience.
"""
from __future__ import annotations

import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

from . import routing
from .platform_info import WINDOWS, Layout, plat, ram_gb, valhalla_env

LLM_PORT, KIWIX_PORT, ROUTE_PORT = 8081, 8090, routing.PORT


def is_up(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
            return True
    except OSError:
        return False


LOG_FILE: Path | None = None   # set by app.py: <kit>/logs/app.log, or the setup cache when there is no kit yet


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), " ", msg, flush=True)
    if LOG_FILE:
        try:
            LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            with LOG_FILE.open("a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
        except OSError:
            pass


class Services:
    def __init__(self, layout: Layout):
        self.L = layout
        self.plat = plat()
        self.children: list[subprocess.Popen] = []
        self.lock = threading.Lock()
        self.llm: subprocess.Popen | None = None
        self.llm_state = "starting"   # starting | loading | ready | missing | error
        self.llm_error = ""
        self.current_size = ""

    # ------------------------------------------------------------------ generic
    def launch(self, cmd: list[str], cwd: Path, log_name: str, env=None) -> subprocess.Popen:
        exe = Path(cmd[0])
        if exe.is_file() and not WINDOWS:
            exe.chmod(exe.stat().st_mode | 0o111)   # exFAT/zip copies may drop the x bit
        self.L.logs.mkdir(parents=True, exist_ok=True)
        out = open(self.L.logs / log_name, "ab")
        flags = 0x08000000 if WINDOWS else 0          # CREATE_NO_WINDOW
        p = subprocess.Popen(cmd, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, env=env, creationflags=flags)
        with self.lock:
            self.children.append(p)
        return p

    def switch_root(self, root: Path) -> None:
        """Point this running app at another kit (setup → "Open the app now") and start its programs."""
        global LOG_FILE
        self.stop_all()
        self.L = Layout(root)
        self.llm, self.llm_state, self.llm_error, self.current_size = None, "starting", "", ""
        LOG_FILE = self.L.logs / "app.log"
        log(f"Now running the kit at {root}")
        threading.Thread(target=self.start_all, daemon=True).start()

    def start_all(self, model_size: str | None = None) -> None:
        threading.Thread(target=self.start_library, daemon=True).start()
        threading.Thread(target=self.start_routes, daemon=True).start()
        self.start_model(model_size or self.default_size())

    def stop_all(self) -> None:
        self.stop_model()
        with self.lock:
            kids = list(self.children)
        for p in kids:
            if p.poll() is None:
                p.terminate()
        for p in kids:
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()

    # ------------------------------------------------------------------ library
    def start_library(self) -> None:
        if is_up(KIWIX_PORT):
            return log("Library already running")
        b = self.L.kiwix_serve(self.plat)
        zims = sorted(self.L.zims.glob("*.zim")) if self.L.zims.is_dir() else []
        if not b.exists() or not zims:
            return log("Library not installed - skipping")
        self.launch([str(b), "--address=127.0.0.1", f"--port={KIWIX_PORT}", *map(str, zims)], self.L.library, "library.log")
        log(f"Library starting ({len(zims)} books)")

    # ------------------------------------------------------------------ routes
    def start_routes(self) -> None:
        if is_up(ROUTE_PORT):
            return log("Route planner already running")
        cmd = routing.service_cmd(self.L.routing)
        if not cmd:
            return log("Route planner not installed - skipping")
        self.launch(cmd, self.L.routing, "routes.log", env=valhalla_env())
        log("Route planner starting (valhalla)")

    # ------------------------------------------------------------------ AI model
    def models(self) -> dict[str, Path]:
        d, m = self.L.models, {}
        for size in ("small", "medium"):
            cur = d / f"{size}.current"
            if cur.is_file():
                f = d / cur.read_text().strip()
                if f.is_file():
                    m[size] = f
        if not m and d.is_dir():   # fall back: smallest = small, largest = medium
            allm = sorted((p for p in d.glob("*.gguf") if not p.name.startswith("mmproj")), key=lambda p: p.stat().st_size)
            if allm:
                m["small"] = allm[0]
            if len(allm) > 1:
                m["medium"] = allm[-1]
        return m

    def default_size(self) -> str:
        m = self.models()
        return "medium" if "medium" in m and (ram_gb() >= 15 or "small" not in m) else "small"

    def start_model(self, size: str) -> None:
        with self.lock:
            self._stop_model_locked()
            m = self.models()
            model = m.get(size) or next(iter(m.values()), None)
            if not model:
                self.llm_state, self.llm_error = "missing", "No model in ai/models"
                return
            self.current_size = next((k for k, v in m.items() if v == model), size)
            b = self.L.llama_server(self.plat)
            if not b.exists():
                self.llm_state, self.llm_error = "missing", f"No AI engine for {self.plat}"
                return
            if is_up(LLM_PORT):
                self.llm_state, self.llm_error = "error", f"Port {LLM_PORT} is busy"
                return
            cmd = [str(b), "-m", str(model), "--host", "127.0.0.1", "--port", str(LLM_PORT), "-c", "12288", "--jinja"]
            if self.plat == "macos-arm64":
                cmd += ["-ngl", "99"]                     # Metal GPU on Apple Silicon
        p = self.launch(cmd, b.parent, "ai-engine.log")
        with self.lock:
            self.llm, self.llm_state, self.llm_error = p, "loading", ""
        log(f"AI model loading: {model.name} ({self.current_size})")
        threading.Thread(target=self._wait_ready, args=(p,), daemon=True).start()

    def _wait_ready(self, p: subprocess.Popen) -> None:
        for _ in range(600):
            if p.poll() is not None or p is not self.llm:
                break
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{LLM_PORT}/health", timeout=2) as r:
                    if r.status == 200:
                        self.llm_state = "ready"
                        return log("AI model ready")
            except Exception:
                pass
            time.sleep(1)
        if p is self.llm:
            self.llm_state, self.llm_error = "error", "The AI engine stopped - see logs/ai-engine.log"

    def _stop_model_locked(self) -> None:
        p, self.llm = self.llm, None
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
            for _ in range(20):
                if not is_up(LLM_PORT):
                    break
                time.sleep(0.25)

    def stop_model(self) -> None:
        with self.lock:
            self._stop_model_locked()

    def status(self) -> dict:
        return {
            "model": {"state": self.llm_state, "error": self.llm_error, "current": self.current_size,
                      "available": {k: {"file": v.name, "gb": round(v.stat().st_size / 1e9, 1)} for k, v in self.models().items()}},
            "library": is_up(KIWIX_PORT), "routes": is_up(ROUTE_PORT), "data": self.L.services_json.is_file(),
            "ram_gb": ram_gb(), "platform": self.plat,
        }
