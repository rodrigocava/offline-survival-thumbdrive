"""config.json on the drive: what the setup wizard chose (place, country, language, downloads).

The Update button re-runs these choices, so this file is the single source of truth for a drive.
"""
from __future__ import annotations

import json
import os
import tempfile

from .platform_info import Layout

VERSION = 1
# Keys safe to show in /api/status (no personal data lives in config.json anyway).
PUBLIC = ("version", "place", "country", "lang", "locale", "bbox", "region", "selected", "updated")


def load(L: Layout) -> dict:
    try:
        return json.loads(L.config.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(L: Layout, data: dict) -> None:
    """Atomic write (temp file + rename) – a half-written config on a yanked drive is worse than none."""
    data = {"version": VERSION, **data}
    L.root.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=L.root, prefix=".config.", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, L.config)


def public(L: Layout) -> dict:
    c = load(L)
    return {k: c[k] for k in PUBLIC if k in c}
