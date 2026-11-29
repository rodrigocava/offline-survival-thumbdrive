"""Valhalla routing: config template, tile build, and turning /route answers into simple steps.

Drive layout (all paths in valhalla.json are RELATIVE to routing/, and valhalla_service runs with
cwd=routing/, so the drive can be mounted anywhere – /Volumes/X, E:\\, /media/...):

    routing/valhalla.json
    routing/tiles/            (graph tiles + admins.sqlite + tz.sqlite)
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from .platform_info import exe, valhalla_bin_dir, valhalla_env

PORT = 8002
MODES = {"foot": "pedestrian", "bike": "bicycle", "car": "auto"}


def build_threads() -> int:
    """Worker threads for valhalla_build_tiles. Each thread holds its own share of the graph in memory:
    Sudeste (864 MB PBF) peaked at 11.3 GB RSS with 12 threads, so cap by RAM, not just by cores.
    SURVIVAL_BUILD_THREADS overrides (tests)."""
    if os.environ.get("SURVIVAL_BUILD_THREADS"):
        return max(1, int(os.environ["SURVIVAL_BUILD_THREADS"]))
    from .platform_info import ram_gb
    ram = ram_gb() or 8
    return max(1, min(os.cpu_count() or 1, int((ram - 4) // 1.5)))


def write_config(routing_dir: Path, port: int = PORT, threads: int | None = None) -> Path:
    """Create routing/valhalla.json with relative paths (uses valhalla_build_config's defaults)."""
    from valhalla import get_config  # type: ignore  # build-time only

    # get_config() resolves paths with strict=True (they must exist), so pass "" and set them after.
    cfg = get_config(tile_extract="", tile_dir="", verbose=True)
    m = cfg["mjolnir"]
    m.update(tile_dir="tiles", tile_extract="tiles.tar", admin="tiles/admins.sqlite",
             timezone="tiles/tz.sqlite", traffic_extract="traffic.tar")
    if threads:
        m["concurrency"] = threads      # only used by the tile build; valhalla_service has its own argument
    cfg["httpd"]["service"]["listen"] = f"tcp://127.0.0.1:{port}"
    cfg["httpd"]["service"]["loopback"] = f"ipc:///tmp/valhalla_loopback_{port}"
    cfg["httpd"]["service"]["interrupt"] = f"ipc:///tmp/valhalla_interrupt_{port}"
    routing_dir.mkdir(parents=True, exist_ok=True)
    out = routing_dir / "valhalla.json"
    out.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    return out


def build_tiles(pbf: Path, routing_dir: Path, log=print) -> None:
    """valhalla_build_tiles from a PBF into routing_dir/tiles (SP region: ~13 s, ~1.6 GB RAM)."""
    b = valhalla_bin_dir()
    if not b:
        raise RuntimeError("pyvalhalla is not installed in this Python")
    threads = build_threads()
    cfg = write_config(routing_dir, threads=threads)
    log(f"Building with {threads} thread(s)")
    (routing_dir / "tiles").mkdir(exist_ok=True)
    cmd = [str(b / exe("valhalla_build_tiles")), "-c", cfg.name, str(pbf.resolve())]
    log("Running " + " ".join(cmd))
    subprocess.run(cmd, cwd=routing_dir, env=valhalla_env(), check=True)


def service_cmd(routing_dir: Path) -> list[str] | None:
    b = valhalla_bin_dir()
    if not b or not (routing_dir / "valhalla.json").is_file() or not (routing_dir / "tiles").is_dir():
        return None
    return [str(b / exe("valhalla_service")), "valhalla.json", "2"]


# Narrative locales Valhalla ships. Anything else (e.g. "fr-LU") silently falls back to English,
# while the bare language ("fr") works – so use the full locale only when it is in this list.
LOCALES = {"bg-BG", "ca-ES", "cs-CZ", "da-DK", "de-DE", "el-GR", "en-GB", "en-US", "es-ES", "et-EE", "fi-FI",
           "fr-FR", "hi-IN", "hu-HU", "it-IT", "ja-JP", "nb-NO", "nl-NL", "pl-PL", "pt-BR", "pt-PT", "ro-RO",
           "ru-RU", "sk-SK", "sl-SI", "sv-SE", "tr-TR", "uk-UA"}


def language(locale: str | None) -> str:
    loc = (locale or "en-US").replace("_", "-")
    return loc if loc in LOCALES else loc.split("-")[0].lower() or "en"


def request(a: dict, b: dict, mode: str, lang: str) -> dict:
    return {"locations": [{"lat": a["lat"], "lon": a["lon"]}, {"lat": b["lat"], "lon": b["lon"]}],
            "costing": MODES.get(mode, "auto"), "language": language(lang),
            "directions_options": {"units": "kilometers"}}


def decode_polyline6(s: str) -> list[list[float]]:
    """Valhalla shapes are Google polylines with 6-digit precision → [[lat, lon], ...]."""
    coords, idx, lat, lon = [], 0, 0, 0
    while idx < len(s):
        for which in (0, 1):
            shift = result = 0
            while True:
                c = ord(s[idx]) - 63
                idx += 1
                result |= (c & 0x1F) << shift
                shift += 5
                if c < 0x20:
                    break
            d = ~(result >> 1) if result & 1 else result >> 1
            if which == 0:
                lat += d
            else:
                lon += d
        coords.append([lat / 1e6, lon / 1e6])
    return coords


def simplify(answer: dict) -> dict:
    """Valhalla /route JSON → {distance_m, time_s, steps: [{text, distance_m}], shape: [[lat, lon]]}."""
    trip = answer["trip"]
    steps, shape = [], []
    for leg in trip["legs"]:
        shape += decode_polyline6(leg.get("shape", ""))
        for m in leg["maneuvers"]:
            steps.append({"text": m.get("instruction", ""), "distance_m": round(m.get("length", 0) * 1000)})
    s = trip["summary"]
    return {"distance_m": round(s["length"] * 1000), "time_s": round(s["time"]), "steps": steps, "shape": shape}
