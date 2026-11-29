#!/usr/bin/env python3
"""Build Valhalla routing data for the drive from an OSM .pbf extract.

    python pipeline/build_routing.py region.osm.pbf <kit>/routing

Writes <out>/valhalla.json (relative paths, localhost:8002) and <out>/tiles/. Needs pyvalhalla
in the running Python (setup/update time only). SP region (153 MB PBF): ~13 s, ~1.6 GB RAM, 157 MB.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
from survival import routing  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pbf", type=Path)
    ap.add_argument("out", type=Path, help="routing folder (e.g. /Volumes/X/SurvivalDrive/routing)")
    a = ap.parse_args()
    routing.build_tiles(a.pbf, a.out)
    print(f"Routing data ready in {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
