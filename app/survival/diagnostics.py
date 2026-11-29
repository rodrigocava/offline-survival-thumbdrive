"""One text block that says what's going on with a kit: system, drive, setup job, services, recent logs.

Shown by GET /diagnostics, copied by the "Copy diagnostics" buttons, printed by `app.py status`.
Meant to be pasted into an AI assistant or a GitHub issue, so it holds no personal files and the
home folder is shown as "~".
"""
from __future__ import annotations

import json
import os
import platform
import sys
import time
from pathlib import Path

from .platform_info import Layout, plat, ram_gb

TAIL = {"setup.log": 40, "app.log": 25, "ai-engine.log": 12, "library.log": 8, "routes.log": 8}


def _gb(n) -> str:
    return f"{(n or 0) / 1e9:.2f} GB"


def _tail(path: Path, n: int) -> list[str]:
    try:
        with path.open("rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 64_000))
            lines = f.read().decode("utf-8", "replace").splitlines()
        return lines[-n:]
    except OSError:
        return []


def _redact(text: str) -> str:
    home = str(Path.home())
    return text.replace(home, "~") if home and home != "/" else text


def _os_name() -> str:
    if sys.platform == "darwin":
        return "macOS " + platform.mac_ver()[0]
    if sys.platform == "win32":
        return "Windows " + platform.version()
    try:
        info = platform.freedesktop_os_release()
        return info.get("PRETTY_NAME") or "Linux"
    except (OSError, AttributeError):
        return "Linux " + platform.release()


def _kit_drive(kit: Path) -> tuple[dict, dict]:
    """The mounted drive holding `kit`, and its boot partition (ours / Ventoy / none)."""
    from . import drives, erase
    try:
        recs = sorted(drives.list_drives(), key=lambda d: len(d["mount"]), reverse=True)
    except Exception:  # noqa: BLE001
        return {}, {}
    rec = next((d for d in recs if str(kit).startswith(d["mount"].rstrip("/\\"))), {})
    boot = erase.boot_partition(rec["mount"]) if rec else {}
    return rec, boot


def collect(L: Layout, setup=None, svc=None) -> dict:
    """Everything as data (for /api/diagnostics and tests)."""
    kit = getattr(setup, "kit", None) or (L.root if (L.root / "config.json").is_file() else None)
    kit = Path(kit) if kit else None
    version_file = Path(__file__).resolve().parent.parent / "VERSION"
    data: dict = {
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "app_version": version_file.read_text().strip() if version_file.is_file() else "dev",
        "platform": plat(), "os": _os_name(), "python": platform.python_version(), "ram_gb": ram_gb(),
        "app_root": str(L.root), "kit": str(kit) if kit else None,
    }
    if kit:
        try:
            conf = json.loads((kit / "config.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            conf = {}
        data["config"] = {"place": (conf.get("place") or {}).get("display_name"), "country": conf.get("country"),
                          "lang": conf.get("lang"), "region": (conf.get("region") or {}).get("extract"),
                          "selected": len(conf.get("selected") or []), "updated": conf.get("updated")}
        rec, boot = _kit_drive(kit)
        data["drive"] = {k: rec.get(k) for k in ("mount", "label", "fs", "total", "free", "removable")} if rec else None
        data["boot"] = (boot or {}).get("kind")
    # Setup job: live from this process, else what the last job saved on the drive.
    progress = None
    if setup is not None and getattr(setup, "engine", None):
        progress = setup.progress()
    elif kit and (kit / ".setup" / "progress.json").is_file():
        try:
            progress = json.loads((kit / ".setup" / "progress.json").read_text(encoding="utf-8"))
            progress["from_file"] = True
        except (OSError, ValueError):
            progress = None
    data["job"] = progress
    if svc is not None:
        s = svc.status()
        data["services"] = {"ai": s["model"]["state"], "ai_error": s["model"]["error"], "ai_model": s["model"]["current"],
                            "library": s["library"], "routes": s["routes"], "data": s["data"]}
    logs = {}
    for name, n in TAIL.items():
        for folder in ([kit / ".setup"] if kit and name == "setup.log" else []) + [L.logs] + ([kit / "logs"] if kit else []):
            lines = _tail(folder / name, n)
            if lines:
                logs[name] = lines
                break
    data["logs"] = logs
    return data


def render(d: dict) -> str:
    """Human/AI-readable text."""
    out = [f"# Survival Drive – diagnostics ({d['generated']})",
           "Paste this into an AI assistant (Claude, ChatGPT…) or a GitHub issue at "
           "github.com/rodrigocava/offline-survival-thumbdrive to get help. It contains no personal files.", "",
           "## System",
           f"- App version: {d['app_version'][:12]} · {d['platform']} · {d['os']} · Python {d['python']} · RAM {d['ram_gb']} GB",
           f"- App running from: {d['app_root']}"]
    out += ["", "## Kit"]
    if not d.get("kit"):
        out.append("- No kit yet (setup not started on a drive).")
    else:
        c = d.get("config") or {}
        out.append(f"- Folder: {d['kit']}")
        out.append(f"- Place: {c.get('place')} ({c.get('country')}, {c.get('lang')}) · map {c.get('region')} · "
                   f"{c.get('selected')} items selected · updated {c.get('updated')}")
        dr = d.get("drive")
        if dr:
            out.append(f"- Drive: {dr.get('label')} ({dr.get('fs')}), {_gb(dr.get('free'))} free of {_gb(dr.get('total'))}"
                       f"{'' if dr.get('removable') else ' – not removable'}")
        out.append(f"- Can start computers (Linux): {d.get('boot') or 'no'}")
    j = d.get("job")
    out += ["", "## Setup / Update job"]
    if not j:
        out.append("- No job has run in this session.")
    else:
        tasks = j.get("tasks") or []
        by = lambda *st: [t for t in tasks if t.get("state") in st]  # noqa: E731
        eta = j.get("eta_s")
        out.append(f"- State: {j.get('state')}{' (last saved on the drive)' if j.get('from_file') else ''} · "
                   f"{_gb(j.get('bytes'))} of {_gb(j.get('total'))}"
                   + (f" · about {int(eta // 60)} min left" if eta else ""))
        for t in by("downloading", "verifying", "extracting", "building"):
            msg = f" – {t['message']}" if t.get("message") else ""
            size = f", {_gb(t.get('bytes'))} of {_gb(t.get('total'))}" if t.get("total") else ""
            out.append(f"- In progress: {t['id']} ({t['state']}{size}){msg}")
        for t in by("error"):
            where = f" at {_gb(t.get('bytes'))} of {_gb(t.get('total'))}" if t.get("total") else ""
            out.append(f"- NEEDS ATTENTION: {t['id']}{where}: {t.get('error')}")
        out.append(f"- Waiting: {len(by('queued'))} · Completed: {len(by('done', 'skipped'))}")
    if d.get("services"):
        s = d["services"]
        out += ["", "## Services",
                f"- AI: {s['ai']}{' (' + s['ai_model'] + ')' if s.get('ai_model') else ''}"
                f"{' – ' + s['ai_error'] if s.get('ai_error') else ''} · Library: {'up' if s['library'] else 'down'} · "
                f"Routes: {'up' if s['routes'] else 'down'} · Services data: {'yes' if s['data'] else 'no'}"]
    for name, lines in (d.get("logs") or {}).items():
        out += ["", f"## {name} (last {len(lines)} lines)", "```", *lines, "```"]
    return _redact("\n".join(out)) + "\n"
