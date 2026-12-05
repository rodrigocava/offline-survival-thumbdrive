"""Start/stop the drive's background programs: library (kiwix-serve), AI (llama-server), routes (valhalla).

Each one is also runnable on its own (see the legacy start scripts); the app only adds convenience.
"""
from __future__ import annotations

import json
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
        self.boot: dict[str, dict] = {}   # library | routes | ai → {state, since, took, expected}
        self.procs: dict[str, subprocess.Popen] = {}   # library | routes → the process we started

    # ------------------------------------------------------------------ startup progress
    # Each background program is timed from launch until it answers. The times are saved in
    # logs/startup.json on the drive, so the next start shows a realistic estimate for *this* drive.
    def _timings_file(self) -> Path:
        return self.L.logs / "startup.json"

    def _timings(self) -> dict:
        try:
            return json.loads(self._timings_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _guess(self, name: str) -> float:
        """First-start estimate from the file sizes (measured on a USB 3 stick); later the saved time."""
        saved = self._timings().get(self._timing_key(name))
        if isinstance(saved, (int, float)) and saved > 0:
            return float(saved)
        gb = lambda files: sum(f.stat().st_size for f in files) / 1e9
        if name == "library":
            return 20 + 7 * gb(self.L.zims.glob("*.zim")) if self.L.zims.is_dir() else 30
        if name == "ai":
            m = self.models().get(self.current_size)
            return 15 + 20 * gb([m]) if m else 60
        return 30.0

    def _timing_key(self, name: str) -> str:
        return f"ai:{self.current_size}" if name == "ai" else name   # small and medium models load differently

    def _boot_start(self, name: str) -> None:
        saved = self._timings().get(self._timing_key(name))
        self.boot[name] = {"state": "starting", "since": time.time(), "took": None, "expected": self._guess(name),
                           "measured": isinstance(saved, (int, float)) and saved > 0}

    def _boot_end(self, name: str, ok: bool) -> None:
        b = self.boot.get(name)
        if not b or b["state"] != "starting":
            return
        b["took"] = round(time.time() - b["since"], 1)
        b["state"] = "ready" if ok else "failed"
        if ok:
            t = self._timings()
            t[self._timing_key(name)] = b["took"]
            try:
                self.L.logs.mkdir(parents=True, exist_ok=True)
                self._timings_file().write_text(json.dumps(t), encoding="utf-8")
            except OSError:
                pass

    def _watch_port(self, name: str, p: subprocess.Popen, port: int, limit: float = 1800) -> None:
        start = time.time()
        while time.time() - start < limit:
            if is_up(port):
                return self._boot_end(name, True)
            if p.poll() is not None:
                break
            time.sleep(1)
        self._boot_end(name, False)

    def startup(self) -> dict:
        now = time.time()
        return {k: {"state": b["state"], "elapsed": round((b["took"] if b["took"] is not None else now - b["since"]), 1),
                    "expected": round(b["expected"]), "measured": b.get("measured", False)} for k, b in self.boot.items()}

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

    def restart_service(self, name: str) -> None:
        """Stop one background program (ours) and start it again: "library", "routes" or "ai"."""
        if name == "ai":
            return self.start_model(self.current_size or self.default_size())
        if name not in ("library", "routes"):
            raise ValueError("unknown service")
        p = self.procs.pop(name, None)
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        port = KIWIX_PORT if name == "library" else ROUTE_PORT
        for _ in range(20):
            if not is_up(port):
                break
            time.sleep(0.25)
        (self.start_library if name == "library" else self.start_routes)()

    # ------------------------------------------------------------------ library
    def start_library(self) -> None:
        if is_up(KIWIX_PORT):
            return log("Library already running")
        b = self.L.kiwix_serve(self.plat)
        zims = sorted(self.L.zims.glob("*.zim")) if self.L.zims.is_dir() else []
        if not b.exists() or not zims:
            return log("Library not installed - skipping")
        self._boot_start("library")
        p = self.procs["library"] = self.launch([str(b), "--address=127.0.0.1", f"--port={KIWIX_PORT}", *map(str, zims)], self.L.library, "library.log")
        log(f"Library starting ({len(zims)} books)")
        self._watch_port("library", p, KIWIX_PORT)

    # ------------------------------------------------------------------ routes
    def start_routes(self) -> None:
        if is_up(ROUTE_PORT):
            return log("Route planner already running")
        cmd = routing.service_cmd(self.L.routing)
        if not cmd:
            return log("Route planner not installed - skipping")
        self._boot_start("routes")
        p = self.procs["routes"] = self.launch(cmd, self.L.routing, "routes.log", env=valhalla_env())
        log("Route planner starting (valhalla)")
        self._watch_port("routes", p, ROUTE_PORT)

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
        self._boot_start("ai")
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
                        self._warm_up(p)
                        if p is not self.llm:
                            return
                        self.llm_state = "ready"
                        self._boot_end("ai", True)
                        return log("AI model ready")
            except Exception:
                pass
            time.sleep(1)
        if p is self.llm:
            self.llm_state, self.llm_error = "error", "The AI engine stopped - see logs/ai-engine.log"
            self._boot_end("ai", False)

    def _warm_up(self, p: subprocess.Popen) -> None:
        """Answer one tiny question before saying "ready".

        llama-server maps the model file and only reads it from the stick when it's first used, so on a
        slow USB drive the person's first question took minutes (measured: 1.2 s per prompt token, 5.7 GB
        model) and looked like no answer. One token of output touches every weight, so later questions
        are fast (23 prompt tokens in 0.2 s)."""
        body = json.dumps({"messages": [{"role": "user", "content": "Hi"}], "max_tokens": 1,
                           "chat_template_kwargs": {"enable_thinking": False}}).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{LLM_PORT}/v1/chat/completions", body,
                                     {"Content-Type": "application/json"})
        t = time.time()
        try:
            with urllib.request.urlopen(req, timeout=1800) as r:
                r.read()
            log(f"AI model warmed up in {time.time() - t:.0f} s")
        except Exception as e:  # still usable, just slow at first
            if p is self.llm:
                log(f"AI warm-up failed ({e}); the first answer may be slow")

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
            "ram_gb": ram_gb(), "platform": self.plat, "startup": self.startup(),
        }
