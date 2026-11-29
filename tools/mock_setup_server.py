#!/usr/bin/env python3
"""Offline setup UI sandbox. Run: python3 tools/mock_setup_server.py [8766].

Open http://127.0.0.1:8766/setup. No external requests, drive access, or downloads
are performed. The first job takes about 30 seconds and ends with one task error;
Resume keeps completed work and succeeds. Cancellation keeps simulated partial
files. Restart this process to reset the scenario. Search for "error" to exercise
the geocoding error message, or "nowhere" for an empty result.
"""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


PAGE = Path(__file__).resolve().parents[1] / "app" / "ui" / "setup.html"
MB = 1_000_000
GB = 1_000_000_000
DURATION = 30.0
PLACES = [
    {"display_name": "São Paulo, Região Sudeste, Brasil", "lat": -23.55,
     "lon": -46.63, "bbox": [-46.83, -24.01, -46.37, -23.36],
     "country_code": "BR", "kind": "municipality"},
    {"display_name": "São Paulo, Região Imediata de São Paulo, Brasil", "lat": -23.5505,
     "lon": -46.6333, "bbox": [-46.83, -24.01, -46.37, -23.36],
     "country_code": "BR", "kind": "city"},
]
DRIVES = [
    {"mount": "/Volumes/EMERGENCY", "label": "EMERGENCY · 64 GB USB",
     "fs": "exfat", "total": 64 * GB, "free": 58 * GB,
     "removable": True, "fat32": False},
    {"mount": "/Volumes/EXISTING-KIT", "label": "EXISTING-KIT · 128 GB USB",
     "fs": "exfat", "total": 128 * GB, "free": 94 * GB,
     "removable": True, "fat32": False},
    {"mount": "/Volumes/OLD-USB", "label": "OLD-USB · 32 GB USB (FAT32)",
     "fs": "fat32", "total": 32 * GB, "free": 25 * GB,
     "removable": True, "fat32": True},
    {"mount": "/Volumes/ALMOST-FULL", "label": "ALMOST-FULL · 16 GB USB",
     "fs": "exfat", "total": 16 * GB, "free": 500 * MB,
     "removable": True, "fat32": False},
]


def item(item_id, title, desc, size, *, recommended=False, requires=()):
    return {"id": item_id, "title": title, "desc": desc, "size": size,
            "recommended": recommended, "required": False,
            "requires": list(requires)}


def make_plan(lang="pt"):
    """All sizes are decimal bytes, as in the real API. Titles are catalog data."""
    if lang not in ("pt", "en", "es"):
        lang = "pt"
    book_language = {"pt": "Português", "en": "English", "es": "Español"}[lang]
    groups = [
        {"id": "maps", "title": "Maps & routes", "items": [
            item("map-extract", "OpenStreetMap data — Sudeste",
                 "Regional map data for southeastern Brazil.", 864 * MB,
                 recommended=True),
            item("map-tiles", "Offline street map",
                 "A detailed, browsable map around São Paulo.", 450 * MB,
                 recommended=True, requires=("map-extract",)),
            item("routing", "Offline directions (walk, bike, car)",
                 "Build routes without an internet connection.", 950 * MB,
                 recommended=True, requires=("map-extract",)),
            item("services", "Hospitals, pharmacies and shelters directory",
                 "Local emergency services, searchable offline.", 15 * MB,
                 recommended=True, requires=("map-extract",)),
        ]},
        {"id": "library", "title": "Offline library", "items": [
            item("wiki-maxi", f"Wikipedia — {book_language} · maxi",
                 "The most complete edition, including pictures.", 20_600 * MB,
                 requires=("readers",)),
            item("wiki-nopic", f"Wikipedia — {book_language} · nopic",
                 "Full articles, without pictures, to save space.", 7_100 * MB,
                 requires=("readers",)),
            item("wiki-mini", f"Wikipedia — {book_language} · mini",
                 "Short introductions for a smaller drive.", 1_700 * MB,
                 recommended=True, requires=("readers",)),
            item("medicine", f"Medical reference — {book_language}",
                 "Offline health reference articles.", 300 * MB,
                 recommended=True, requires=("readers",)),
            item("wikivoyage", f"Wikivoyage — {book_language}",
                 "Practical destination and travel information.", 60 * MB,
                 recommended=True, requires=("readers",)),
            item("wiktionary", f"Wiktionary — {book_language}",
                 "An offline dictionary.", 370 * MB, requires=("readers",)),
            item("ifixit", "iFixit repair guides",
                 "Illustrated repair instructions for everyday equipment.",
                 3_600 * MB, recommended=True, requires=("readers",)),
        ]},
        {"id": "ai", "title": "AI assistant", "items": [
            item("ai-engine", "Offline AI engine · 4 platforms",
                 "Apple Silicon Mac, Windows x64, Linux x64 and Linux arm64.",
                 250 * MB, recommended=True),
            item("model-small", "Small AI model · 2.7 GB",
                 "A compact multilingual helper for everyday questions.",
                 2_700 * MB, recommended=True, requires=("ai-engine",)),
            item("model-medium", "Medium AI model · 5.7 GB",
                 "More capable; needs more memory and storage.",
                 5_700 * MB, requires=("ai-engine",)),
        ]},
        {"id": "apps", "title": "Apps", "items": [
            item("readers", "Offline library readers · all platforms",
                 "Read the downloaded books using Kiwix.", 60 * MB,
                 recommended=True),
            item("organic-maps", "Organic Maps · Android APK",
                 "An offline maps app installer for an Android phone.",
                 120 * MB, recommended=True),
        ]},
        {"id": "linux", "title": "Bootable Linux (Ventoy drives only)", "items": [
            item("linux-mint", "Linux Mint · live ISO",
                 "Boot a computer into Linux using a Ventoy-prepared drive.",
                 2_900 * MB),
        ]},
    ]
    common = ["map-extract", "map-tiles", "routing", "services", "medicine",
              "wikivoyage", "wiktionary", "ifixit", "readers", "ai-engine",
              "model-small", "organic-maps"]
    return {"country": "BR", "lang": lang, "languages": ["pt", "en", "es"],
            "region": {"bbox": [-47.05, -24.10, -46.21, -23.00],
                       "width_km": 85, "height_km": 122, "extract": "Sudeste"},
            "groups": groups,
            "base": {"id": "app", "title": "SurvivalDrive + emergency numbers and cards",
                     "size": 60 * MB},
            "presets": {"32": common + ["wiki-mini"],
                        "64": common + ["wiki-maxi"],
                        "128": common + ["wiki-maxi", "model-medium", "linux-mint"]}}


class MockState:
    def __init__(self):
        self.lock = threading.RLock()
        self.plan = make_plan()
        self.config = None
        self.job = {"state": "idle", "kit": None, "bytes": 0, "total": 0,
                    "speed_bps": 0, "eta_s": None, "started": None, "tasks": []}
        self.clock_started = 0.0
        self.initial_bytes = 0
        self.pending = []
        self.baselines = {}
        self.error_shown = False
        self.fail_id = None

    def catalog(self):
        return {entry["id"]: entry for group in self.plan["groups"]
                for entry in group["items"]}

    def validate(self, body):
        mount, selected = body.get("mount"), body.get("items")
        if not any(d["mount"] == mount for d in DRIVES):
            raise ValueError("Choose one of the mock USB drives.")
        if not isinstance(selected, list) or not all(isinstance(i, str) for i in selected):
            raise ValueError("items must be a list of item IDs.")
        catalog = self.catalog()
        if len(set(selected)) != len(selected) or any(i not in catalog for i in selected):
            raise ValueError("Unknown or duplicate item ID.")
        for selected_id in selected:
            if any(dep not in selected for dep in catalog[selected_id]["requires"]):
                raise ValueError("Select the required dependencies too.")
        return mount, selected

    def check(self, body):
        mount, selected = self.validate(body)
        drive = next(d for d in DRIVES if d["mount"] == mount)
        need = self.plan["base"]["size"] + sum(self.catalog()[i]["size"] for i in selected)
        issues = []
        if drive["fat32"]:
            issues.append("FAT32 is not suitable for this kit. Back up your files before reformatting as exFAT.")
        if need > drive["free"]:
            issues.append("Not enough free space. Choose fewer contents or a larger drive.")
        if "linux-mint" in selected:
            # Only the existing-kit fixture stands in for a Ventoy-prepared drive.
            if mount != "/Volumes/EXISTING-KIT":
                issues.append("This mock drive is not prepared with Ventoy. Prepare it first, or remove Linux Mint.")
        return {"ok": not issues, "need": need, "free": drive["free"],
                "kit": mount + "/SurvivalDrive", "issues": issues,
                "existing": mount == "/Volumes/EXISTING-KIT"}

    def snapshot(self):
        """Derive background work from monotonic time, even with no open tab."""
        if self.job["state"] != "running":
            return copy.deepcopy(self.job)
        elapsed = max(0.0, time.monotonic() - self.clock_started)
        fraction = min(1.0, elapsed / DURATION)
        count = len(self.pending)
        for index, task in enumerate(self.pending):
            local = min(1.0, max(0.0, fraction * count - index))
            baseline = self.baselines[task["id"]]
            if task["total"] is None:
                task["state"] = "done" if local >= 1 else "building" if local > 0 else "queued"
            else:
                target = int(task["total"] * .72) if task["id"] == self.fail_id else task["total"]
                target = max(baseline, target)
                task["bytes"] = int(baseline + (target - baseline) * min(1.0, local / .88))
                task["state"] = ("done" if local >= 1 else "extracting" if local > .96
                                 else "verifying" if local > .88 else "downloading"
                                 if local > 0 else "queued")
                task["speed_bps"] = ((target - baseline) * count / (DURATION * .88)
                                     if task["state"] == "downloading" else 0)
                if task["id"] == self.fail_id and local >= 1:
                    task["state"] = "error"
                    task["bytes"] = target
                    task["error"] = "Mock connection interrupted. Choose Resume to retry this file."
        self.job["bytes"] = sum(task["bytes"] for task in self.job["tasks"])
        self.job["speed_bps"] = sum(task["speed_bps"] for task in self.job["tasks"])
        self.job["eta_s"] = math.ceil(max(0, DURATION - elapsed))
        if fraction >= 1:
            self.job["state"] = "error" if self.fail_id else "done"
            self.job["eta_s"] = 0
            self.job["speed_bps"] = 0
            if self.fail_id:
                self.error_shown = True
        return copy.deepcopy(self.job)

    def start(self, body):
        self.snapshot()
        if self.job["state"] == "running":
            return 409, {"error": "A mock download is already running."}
        checked = self.check(body)
        if not checked["ok"]:
            return 400, {"error": " ".join(checked["issues"])}
        if not isinstance(body.get("place"), dict):
            raise ValueError("Choose a place first.")
        mount, selected = self.validate(body)
        if body.get("lang") not in ("pt", "en", "es"):
            raise ValueError("Choose a supported content language.")
        old_config = self.config
        same_target = (old_config and old_config["mount"] == mount
                       and old_config.get("lang") == body["lang"]
                       and old_config.get("place") == body["place"])
        old_tasks = {task["id"]: task for task in self.job["tasks"]} if same_target else {}
        catalog = self.catalog()
        entries = [self.plan["base"]] + [catalog[i] for i in selected]
        tasks = []
        for entry in entries:
            previous = old_tasks.get(entry["id"], {})
            complete = previous.get("state") in ("done", "skipped")
            tasks.append({"id": entry["id"], "title": entry["title"],
                          "state": "skipped" if complete else "queued",
                          "bytes": entry["size"] if complete else previous.get("bytes", 0),
                          "total": entry["size"], "speed_bps": 0, "error": None})
        if "routing" in selected:
            previous = old_tasks.get("build-routing", {})
            tasks.append({"id": "build-routing", "title": "Build offline directions",
                          "state": "skipped" if previous.get("state") in ("done", "skipped") else "queued",
                          "bytes": 0, "total": None, "speed_bps": 0, "error": None})
        self.pending = [task for task in tasks if task["state"] != "skipped"]
        # A fixed error on the first attempt, including a minimal base-only kit.
        candidates = [task for task in self.pending if task["total"]]
        failure = next((task for task in candidates if task["id"] == "wikivoyage"),
                       candidates[-1] if candidates else None)
        self.fail_id = failure["id"] if failure and not self.error_shown else None
        if self.fail_id:
            # Error last so the first attempt demonstrates a full ~30-second job.
            self.pending.sort(key=lambda task: task["id"] == self.fail_id)
        self.baselines = {task["id"]: task["bytes"] for task in self.pending}
        self.initial_bytes = sum(task["bytes"] for task in tasks)
        self.clock_started = time.monotonic()
        self.config = copy.deepcopy(body)
        self.job = {"state": "running" if self.pending else "done", "kit": checked["kit"],
                    "bytes": self.initial_bytes, "total": sum(task["total"] or 0 for task in tasks),
                    "speed_bps": 0, "eta_s": math.ceil(DURATION) if self.pending else 0,
                    "started": time.time(), "tasks": tasks}
        return 200, {"ok": True}


STATE = MockState()


class Handler(BaseHTTPRequestHandler):
    server_version = "SurvivalDriveMock/1.0"

    def send_bytes(self, status, payload, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            pass  # A debounced city search may intentionally be aborted.

    def send_json(self, status, data):
        self.send_bytes(status, json.dumps(data, ensure_ascii=False).encode("utf-8"),
                        "application/json; charset=utf-8")

    def do_GET(self):
        parsed = urlsplit(self.path)
        query = parse_qs(parsed.query)
        if parsed.path in ("/setup", "/setup/", "/"):
            self.send_bytes(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        elif parsed.path == "/api/setup/geocode":
            text = query.get("q", [""])[0].strip().casefold()
            if text == "error":
                self.send_json(503, {"error": "Mock city search is temporarily unavailable."})
            else:
                self.send_json(200, {"results": [] if len(text) < 2 or text == "nowhere" else PLACES})
        elif parsed.path == "/api/setup/drives":
            self.send_json(200, {"drives": DRIVES})
        elif parsed.path == "/api/setup/progress":
            with STATE.lock:
                self.send_json(200, STATE.snapshot())
        elif parsed.path == "/favicon.ico":
            self.send_bytes(204, b"", "image/x-icon")
        else:
            self.send_json(404, {"error": "Unknown mock endpoint."})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 <= length <= 128 * 1024:
                self.send_json(413, {"error": "Request body is too large."})
                return
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("Expected a JSON object.")
        except (ValueError, UnicodeDecodeError):
            self.send_json(400, {"error": "Send a valid JSON object."})
            return
        path = urlsplit(self.path).path
        with STATE.lock:
            try:
                status = 200
                if path == "/api/setup/plan":
                    if not isinstance(body.get("place"), dict):
                        raise ValueError("Choose a place first.")
                    if STATE.snapshot()["state"] == "running":
                        self.send_json(409, {"error": "Wait for the running download before changing the plan."})
                        return
                    # Match the browser's Accept-Language against the canned country languages.
                    accepted = [part.split(";")[0].strip().split("-")[0].lower()
                                for part in self.headers.get("Accept-Language", "pt").split(",")]
                    lang = body.get("lang") or next((l for l in accepted if l in ("pt", "en", "es")), "pt")
                    STATE.plan = make_plan(lang)
                    data = STATE.plan
                elif path == "/api/setup/check":
                    data = STATE.check(body)
                elif path == "/api/setup/start":
                    status, data = STATE.start(body)
                elif path == "/api/setup/cancel":
                    STATE.snapshot()
                    if STATE.job["state"] == "running":
                        STATE.job["state"] = "cancelled"
                        STATE.job["speed_bps"] = 0
                        STATE.job["eta_s"] = None
                        for task in STATE.job["tasks"]:
                            task["speed_bps"] = 0
                    data = {"ok": True}
                elif path == "/api/update":
                    if STATE.config is None:
                        status, data = 400, {"error": "No mock kit yet. Complete setup first."}
                    else:
                        status, data = STATE.start(copy.deepcopy(STATE.config))
                else:
                    status, data = 404, {"error": "Unknown mock endpoint."}
                self.send_json(status, data)
            except (ValueError, TypeError, KeyError) as exc:
                self.send_json(400, {"error": str(exc)})


def main():
    if len(sys.argv) > 2:
        raise SystemExit("Usage: python3 tools/mock_setup_server.py [port]")
    try:
        port = int(sys.argv[1]) if len(sys.argv) == 2 else 8766
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        raise SystemExit("Port must be a number between 1 and 65535.") from None
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    print(f"Offline mock setup: http://127.0.0.1:{port}/setup", flush=True)
    print("Fake drives only; first download errors after ~30 s. Resume succeeds.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped mock setup server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
