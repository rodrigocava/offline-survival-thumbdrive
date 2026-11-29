#!/usr/bin/env python3
"""
Render a printable / zoomable vector PDF street map from an OpenStreetMap .osm.pbf file.

Default: the whole municipality of São Paulo on one A0 page (~1:60 000), with every
street drawn, street names (tiny, but sharp when you zoom in and searchable with Ctrl+F),
neighbourhood names, metro/train stations, rivers, parks and a reference grid.

    python render_map.py sp.osm.pbf sao-paulo.pdf
    python render_map.py sp.osm.pbf centro.pdf --bbox -46.70,-23.60,-46.60,-23.52 --paper A2 --title "São Paulo – Centro"

Requires: pip install osmium matplotlib numpy
Map data © OpenStreetMap contributors, ODbL.
"""
import argparse
import datetime as dt
import math
import re
import string
import sys
from collections import defaultdict

import numpy as np
import osmium
import osmium.filter
import matplotlib

matplotlib.use("pdf")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection, PathCollection
from matplotlib.path import Path
import matplotlib.patheffects as pe

# São Paulo municipality (incl. the rural south down to Marsilac)
DEFAULT_BBOX = (-46.83, -24.01, -46.36, -23.35)
PAPER_MM = {"A0": (841, 1189), "A1": (594, 841), "A2": (420, 594), "A3": (297, 420), "A4": (210, 297)}

# ---- road styling: (casing colour, fill colour, fill width pt, casing extra pt, z-order, label size pt)
ROAD_STYLE = {
    "motorway":    ("#c24e6b", "#e892a2", 2.4, 0.6, 9, 3.2),
    "trunk":       ("#c76b4f", "#f9b29c", 2.0, 0.5, 8, 3.0),
    "primary":     ("#a9772f", "#fcd6a4", 1.6, 0.45, 7, 2.6),
    "secondary":   ("#8f9235", "#f7fabf", 1.2, 0.4, 6, 2.0),
    "tertiary":    ("#9a9a9a", "#ffffff", 0.9, 0.35, 5, 1.8),
    "residential": ("#b5b5b5", "#ffffff", 0.5, 0.25, 4, 1.3),
    "service":     (None,      "#d4d0c8", 0.2, 0.0, 3, None),
    "path":        (None,      "#e0907a", 0.15, 0.0, 3, None),
}
HIGHWAY_CLASS = {
    "motorway": "motorway", "motorway_link": "motorway",
    "trunk": "trunk", "trunk_link": "trunk",
    "primary": "primary", "primary_link": "primary",
    "secondary": "secondary", "secondary_link": "secondary",
    "tertiary": "tertiary", "tertiary_link": "tertiary",
    "residential": "residential", "unclassified": "residential", "living_street": "residential",
    "road": "residential", "pedestrian": "residential",
    "service": "service", "track": "service",
    "footway": "path", "path": "path", "cycleway": "path", "steps": "path",
}
LABEL_CELL_DEG = {  # repeat a street's name at most once per grid cell of this size
    "motorway": 0.03, "trunk": 0.025, "primary": 0.02, "secondary": 0.015, "tertiary": 0.012, "residential": 0.008,
}
URGENT_CS = re.compile(r"\b(UPA|AMA|PS|PA|UPA24h|AMA24h)\b")
URGENT_CI = re.compile(r"pronto[ -]?(socorro|atendimento)|emerg[êe]ncia", re.I)
UBS_RE = re.compile(r"\b(UBS|ESF|USF)\b|unidade b[áa]sica|posto de sa[úu]de", re.I)


def health_kind(t):
    """'hospital', 'urgent' (UPA / AMA / pronto-socorro), 'ubs' or None, from OSM tags (shared with poi_directory.py)."""
    am, hc, name = t.get("amenity"), t.get("healthcare"), t.get("name") or ""
    if am == "hospital" or hc == "hospital":
        return "hospital"
    if am in ("clinic", "doctors") or hc in ("clinic", "centre", "doctor"):
        if URGENT_CS.search(name) or URGENT_CI.search(name) or t.get("emergency") == "yes":
            return "urgent"
        if UBS_RE.search(name):
            return "ubs"
    return None


def area_centroid(area):
    """Rough centroid (mean of the first outer ring) of an osmium Area."""
    for outer in area.outer_rings():
        pts = [(n.lon, n.lat) for n in outer if n.location.valid()]
        if pts:
            a = np.array(pts)
            return float(a[:, 0].mean()), float(a[:, 1].mean())
    return None


def dedupe(points, km=0.3):
    """Drop entries with the same name within `km` of an earlier one (node + building outline of the same place)."""
    seen = defaultdict(list)
    out = []
    for p in points:
        lon, lat, name = p[0], p[1], p[2]
        key = name.strip().lower()
        if any(abs(lon - a) * 102 < km and abs(lat - b) * 111 < km for a, b in seen[key]):
            continue
        seen[key].append((lon, lat))
        out.append(p)
    return out


BG = "#f2efe9"
WATER = "#aad3df"
GREEN = "#c8e3b0"
FOREST = "#add19e"


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("pbf")
    p.add_argument("pdf")
    p.add_argument("--bbox", default=",".join(map(str, DEFAULT_BBOX)), help="minlon,minlat,maxlon,maxlat")
    p.add_argument("--paper", default="A0", choices=PAPER_MM.keys())
    p.add_argument("--title", default="São Paulo")
    p.add_argument("--no-street-names", action="store_true", help="only label major roads")
    return p.parse_args()


class Collector:
    def __init__(self, bbox):
        self.bbox = bbox
        self.roads = defaultdict(list)          # class -> [ndarray (n,2)]
        self.bridges = defaultdict(list)
        self.rail = []
        self.waterways = []                     # (ndarray, width)
        self.water_paths, self.green_paths, self.forest_paths = [], [], []
        self.boundary = []
        self.places = []                        # (lon, lat, name, kind)
        self.stations = []                      # (lon, lat, name, kind)
        self.health = []                        # (lon, lat, name, kind) hospitals and UPA/AMA
        self.labels = {}                        # (name, cls, cell) -> (length, lon, lat, angle)

    # -- helpers
    def _inside(self, xs, ys):
        b = self.bbox
        return not (xs.max() < b[0] or xs.min() > b[2] or ys.max() < b[1] or ys.min() > b[3])

    @staticmethod
    def _coords(nodes):
        try:
            return np.array([(n.lon, n.lat) for n in nodes], dtype=np.float64)
        except osmium.InvalidLocationError:
            pts = []
            for n in nodes:
                if n.location.valid():
                    pts.append((n.lon, n.lat))
            return np.array(pts, dtype=np.float64) if len(pts) >= 2 else None

    def _ring_path(self, area):
        verts, codes = [], []
        for outer in area.outer_rings():
            rings = [outer] + list(area.inner_rings(outer))
            for ring in rings:
                pts = [(n.lon, n.lat) for n in ring]
                if len(pts) < 3:
                    continue
                verts.extend(pts)
                codes.extend([Path.MOVETO] + [Path.LINETO] * (len(pts) - 2) + [Path.CLOSEPOLY])
        if not verts:
            return None
        v = np.array(verts)
        if not self._inside(v[:, 0], v[:, 1]):
            return None
        return Path(v, codes)

    # -- handlers
    def node(self, n):
        t = n.tags
        if not n.location.valid():
            return
        lon, lat = n.location.lon, n.location.lat
        b = self.bbox
        if not (b[0] <= lon <= b[2] and b[1] <= lat <= b[3]):
            return
        name = t.get("name")
        if not name:
            return
        hk = health_kind(t)
        if hk in ("hospital", "urgent"):
            self.health.append((lon, lat, name, hk))
        place = t.get("place")
        if place in ("suburb", "quarter", "neighbourhood", "city_district", "borough"):
            self.places.append((lon, lat, name, place))
        if t.get("railway") in ("station", "halt") or (t.get("public_transport") == "station"):
            kind = "subway" if (t.get("station") == "subway" or t.get("subway") == "yes") else "train"
            self.stations.append((lon, lat, name, kind))

    def way(self, w):
        t = w.tags
        hw = t.get("highway")
        rw = t.get("railway")
        ww = t.get("waterway")
        if not (hw or rw or ww):
            return
        c = self._coords(w.nodes)
        if c is None or len(c) < 2 or not self._inside(c[:, 0], c[:, 1]):
            return
        if hw:
            cls = HIGHWAY_CLASS.get(hw)
            if not cls:
                return
            (self.bridges if t.get("bridge") in ("yes", "viaduct") and cls not in ("service", "path") else self.roads)[cls].append(c)
            name = t.get("name")
            if name and cls in LABEL_CELL_DEG and not hw.endswith("_link"):
                self._add_label(name, cls, c)
        elif rw in ("rail", "light_rail", "narrow_gauge") and t.get("tunnel") != "yes" and t.get("service") is None:
            self.rail.append(c)
        elif rw == "subway" and t.get("tunnel") != "yes":
            self.rail.append(c)
        elif ww in ("river", "canal", "stream"):
            self.waterways.append((c, 1.6 if ww in ("river", "canal") else 0.4))

    def _add_label(self, name, cls, c):
        lat0 = math.radians(c[:, 1].mean())
        x = c[:, 0] * math.cos(lat0)
        y = c[:, 1]
        seg = np.hypot(np.diff(x), np.diff(y))
        length = seg.sum()
        i = int(seg.argmax())
        mx, my = (c[i, 0] + c[i + 1, 0]) / 2, (c[i, 1] + c[i + 1, 1]) / 2
        ang = math.degrees(math.atan2(y[i + 1] - y[i], x[i + 1] - x[i]))
        if ang > 90:
            ang -= 180
        elif ang < -90:
            ang += 180
        cell_size = LABEL_CELL_DEG[cls]
        key = (name, cls, int(mx // cell_size), int(my // cell_size))
        if key not in self.labels or self.labels[key][0] < length:
            self.labels[key] = (length, mx, my, ang, seg[i])

    def area(self, a):
        t = a.tags
        hk = health_kind(t)
        if hk in ("hospital", "urgent") and t.get("name"):
            c = area_centroid(a)
            b = self.bbox
            if c and b[0] <= c[0] <= b[2] and b[1] <= c[1] <= b[3]:
                self.health.append((c[0], c[1], t.get("name"), hk))
            return
        nat, lu, le = t.get("natural"), t.get("landuse"), t.get("leisure")
        target = None
        if nat == "water" or lu in ("reservoir", "basin") or "water" in t and nat is None and lu is None:
            target = self.water_paths
        elif nat in ("wood",) or lu == "forest":
            target = self.forest_paths
        elif le in ("park", "garden", "nature_reserve", "golf_course") or lu in ("grass", "recreation_ground", "cemetery", "meadow") or nat in ("scrub", "grassland"):
            target = self.green_paths
        elif t.get("boundary") == "administrative" and t.get("admin_level") == "8" and t.get("name") == "São Paulo":
            target = self.boundary
        if target is None:
            return
        p = self._ring_path(a)
        if p is not None:
            target.append(p)


def collect(pbf, bbox):
    col = Collector(bbox)
    keys = ("highway", "railway", "waterway", "natural", "landuse", "leisure", "water", "boundary", "place",
            "public_transport", "amenity", "healthcare")
    fp = (osmium.FileProcessor(pbf)
          .with_locations(storage="flex_mem")
          .with_areas(osmium.filter.KeyFilter("natural", "landuse", "leisure", "water", "boundary", "amenity", "healthcare"))
          .with_filter(osmium.filter.KeyFilter(*keys)))
    count = 0
    for obj in fp:
        count += 1
        if count % 500000 == 0:
            print(f"  … {count:,} objects", file=sys.stderr, flush=True)
        if obj.is_area():
            col.area(obj)
        elif obj.is_way():
            col.way(obj)
        elif obj.is_node():
            col.node(obj)
    return col


MARGIN, HEADER = 0.025, 0.05
LETTERS = [a + b for a in [""] + list(string.ascii_uppercase) for b in string.ascii_uppercase]


def map_frame(bbox, paper):
    """Page size and exact map extent for a bbox on a paper size (shared with poi_directory.py)."""
    w_mm, h_mm = PAPER_MM[paper]
    minlon, minlat, maxlon, maxlat = bbox
    k = math.cos(math.radians((minlat + maxlat) / 2))
    if (maxlon - minlon) * 111.32 * k > (maxlat - minlat) * 110.57:   # landscape for wide areas
        w_mm, h_mm = h_mm, w_mm
    ax_w_in = w_mm / 25.4 * (1 - 2 * MARGIN)
    ax_h_in = h_mm / 25.4 * (1 - 2 * MARGIN - HEADER)
    upi = max((maxlon - minlon) * k / ax_w_in, (maxlat - minlat) / ax_h_in)   # lat-degrees per inch
    cx, cy = (minlon + maxlon) / 2, (minlat + maxlat) / 2
    hw, hh = upi * ax_w_in / 2 / k, upi * ax_h_in / 2
    x0, x1, y0, y1 = cx - hw, cx + hw, cy - hh, cy + hh
    scale = upi * 110.57 / 25.4 * 1e6
    width_km = (x1 - x0) * 111.32 * k
    max_cols = max(w_mm / 30, 6)          # ~3 cm grid squares on paper
    grid_km = min([v for v in (0.25, 0.5, 1, 2, 5) if width_km / v <= max_cols] or [5])
    return dict(w_mm=w_mm, h_mm=h_mm, k=k, x0=x0, x1=x1, y0=y0, y1=y1, scale=scale,
                grid_km=grid_km, step_lon=grid_km / (111.32 * k), step_lat=grid_km / 110.57)


def grid_ref(fr, lon, lat):
    """'C7'-style reference (column letter from the left, row number from the top), or None if off the map."""
    if not (fr["x0"] <= lon < fr["x1"] and fr["y0"] < lat <= fr["y1"]):
        return None
    i = int((lon - fr["x0"]) // fr["step_lon"])
    j = int((fr["y1"] - lat) // fr["step_lat"])
    return f"{LETTERS[i]}{j + 1}"


def render(col, out, bbox, paper, title, street_names=True):
    fr = map_frame(bbox, paper)
    w_mm, h_mm, k, scale = fr["w_mm"], fr["h_mm"], fr["k"], fr["scale"]
    # Page furniture (title, legend) scales with the paper; map symbols scale with the map scale,
    # tuned for the default (whole city on A0, about 1:68 000).
    s_page = max((w_mm * h_mm / (841 * 1189)) ** 0.5, 0.4)
    s = min(max(68000 / scale, 0.6), 4.0)
    print(f"  paper {paper} {w_mm}x{h_mm} mm, scale ≈ 1:{scale:,.0f}", file=sys.stderr)

    fig = plt.figure(figsize=(w_mm / 25.4, h_mm / 25.4))
    fig.patch.set_facecolor("white")
    margin, header = MARGIN, HEADER
    ax = fig.add_axes([margin, margin, 1 - 2 * margin, 1 - 2 * margin - header])
    ax.set_facecolor(BG)
    ax.set_xlim(fr["x0"], fr["x1"])
    ax.set_ylim(fr["y0"], fr["y1"])
    ax.set_autoscale_on(False)
    ax.set_xticks([]); ax.set_yticks([])

    def lines(segs, color, lw, z, **kw):
        if segs:
            ax.add_collection(LineCollection(segs, colors=color, linewidths=lw * s, zorder=z,
                                             capstyle="round", joinstyle="round", **kw))

    for paths, col_ in ((col.green_paths, GREEN), (col.forest_paths, FOREST), (col.water_paths, WATER)):
        if paths:
            ax.add_collection(PathCollection(paths, facecolors=col_, edgecolors="none", zorder=1))
    rivers = [c for c, wdt in col.waterways if wdt > 1]
    streams = [c for c, wdt in col.waterways if wdt <= 1]
    lines(rivers, WATER, 1.6, 1.5)
    lines(streams, WATER, 0.4, 1.5)

    order = ["path", "service", "residential", "tertiary", "secondary", "primary", "trunk", "motorway"]
    for group, zoff in ((col.roads, 0), (col.bridges, 20)):
        for cls in order:
            casing, fill, fw, cw, z, _ = ROAD_STYLE[cls]
            segs = group.get(cls, [])
            if casing:
                lines(segs, casing, fw + cw, z + zoff)
            lines(segs, fill, fw, z + zoff + 0.5, linestyles="dashed" if cls == "path" else "solid")

    lines(col.rail, "#707070", 0.7, 30)
    lines(col.rail, "white", 0.35, 30.1, linestyles=(0, (4, 4)))
    if col.boundary:
        ax.add_collection(PathCollection(col.boundary, facecolors="none", edgecolors="#9e5aa8",
                                         linewidths=1.5 * s, linestyles="--", zorder=31, alpha=0.7))

    halo = [pe.withStroke(linewidth=1.2 * s, foreground="white")]
    # street names
    n_labels = 0
    for (name, cls, _, _), (length, x, y, ang, seglen) in col.labels.items():
        size = ROAD_STYLE[cls][5]
        if cls == "residential" and not street_names:
            continue
        if cls == "tertiary" and not street_names:
            continue
        ax.text(x, y, name, fontsize=size * s, rotation=ang, rotation_mode="anchor",
                ha="center", va="center", color="#333333", zorder=40, clip_on=True,
                path_effects=halo if cls in ("motorway", "trunk", "primary") else None)
        n_labels += 1
    # neighbourhoods
    for lon, lat, name, kind in col.places:
        big = kind in ("suburb", "borough", "city_district")
        ax.text(lon, lat, name.upper() if big else name, fontsize=(6.5 if big else 3.5) * s,
                color="#5a4a63" if big else "#6b6b6b", ha="center", va="center", zorder=45,
                fontweight="bold" if big else "normal", clip_on=True, path_effects=[pe.withStroke(linewidth=2 * s, foreground=BG)])
    # stations
    for kind, colr in (("subway", "#1f3f99"), ("train", "#5b6b7c")):
        pts = [(lon, lat, name) for lon, lat, name, k_ in col.stations if k_ == kind]
        if pts:
            arr = np.array([(p[0], p[1]) for p in pts])
            ax.scatter(arr[:, 0], arr[:, 1], s=(9 * s) ** 2 / 4, c=colr, edgecolors="white", linewidths=0.6 * s, zorder=50)
            for lon, lat, name in pts:
                ax.text(lon, lat, "  " + name, fontsize=3.2 * s, color=colr, ha="left", va="center",
                        zorder=51, clip_on=True, path_effects=halo)

    # hospitals and urgent care
    for kind, marker, size, label_size in (("hospital", "s", 11, 3.4), ("urgent", "o", 8, 2.8)):
        pts = [p for p in dedupe(col.health) if p[3] == kind]
        if pts:
            arr = np.array([(p[0], p[1]) for p in pts])
            ax.scatter(arr[:, 0], arr[:, 1], s=(size * s) ** 2 / 4, c="#c8102e", marker=marker,
                       edgecolors="white", linewidths=0.6 * s, zorder=52)
            for lon, lat, name, _ in pts:
                ax.text(lon, lat, "H" if kind == "hospital" else "+", fontsize=size * 0.45 * s, color="white",
                        ha="center", va="center", fontweight="bold", zorder=53, clip_on=True)
                ax.text(lon, lat - 0.0006 * size / 8, name, fontsize=label_size * s, color="#c8102e", ha="center",
                        va="top", zorder=53, clip_on=True, path_effects=halo)

    # reference grid: ~3 cm squares on paper, rounded to 0.25/0.5/1/2/5 km
    x0, x1, y0, y1 = fr["x0"], fr["x1"], fr["y0"], fr["y1"]
    grid_km, step_lon, step_lat = fr["grid_km"], fr["step_lon"], fr["step_lat"]
    xs = np.arange(x0, x1 + 1e-9, step_lon); ys = np.arange(y1, y0 - 1e-9, -step_lat)
    for gx in xs:
        ax.axvline(gx, color="#7a8fb0", lw=0.3 * s, alpha=0.35, zorder=60)
    for gy in ys:
        ax.axhline(gy, color="#7a8fb0", lw=0.3 * s, alpha=0.35, zorder=60)
    letters = LETTERS
    for i in range(len(xs)):
        cx = xs[i] + step_lon / 2
        if cx < x1:
            for yy, va in ((y1, "bottom"), (y0, "top")):
                ax.text(cx, yy, letters[i], fontsize=5 * s_page, ha="center", va=va, color="#4a5e80", clip_on=False)
    for j in range(len(ys)):
        cy = ys[j] - step_lat / 2
        if cy > y0:
            for xx, ha in ((x0, "right"), (x1, "left")):
                ax.text(xx, cy, f" {j + 1} ", fontsize=5 * s_page, ha=ha, va="center", color="#4a5e80", clip_on=False)

    # header
    fig.text(margin, 1 - margin - header * 0.35, title, fontsize=40 * s_page, fontweight="bold", va="center", color="#2b2b2b")
    today = dt.date.today().isoformat()
    fig.text(1 - margin, 1 - margin - header * 0.25,
             f"Map data © OpenStreetMap contributors (ODbL) · openstreetmap.org/copyright · rendered {today}",
             fontsize=7 * s_page, ha="right", va="center", color="#555")
    fig.text(1 - margin, 1 - margin - header * 0.55,
             f"Grid squares are {grid_km:g} km. Street names are tiny on paper; zoom in or use Ctrl+F / ⌘F to find a street.",
             fontsize=7 * s_page, ha="right", va="center", color="#555")
    # legend
    lx = margin
    ly = 1 - margin - header * 0.8
    items = [("Motorway", "motorway"), ("Trunk", "trunk"), ("Primary", "primary"), ("Secondary", "secondary"), ("Street", "residential")]
    for i, (lab, cls) in enumerate(items):
        xx = lx + i * 0.08
        fig.add_artist(plt.Line2D([xx, xx + 0.025], [ly, ly], color=ROAD_STYLE[cls][1], lw=4 * s_page,
                                  path_effects=[pe.withStroke(linewidth=5 * s_page, foreground=ROAD_STYLE[cls][0] or "#999")]))
        fig.text(xx + 0.03, ly, lab, fontsize=7 * s_page, va="center")
    xx = lx + len(items) * 0.08
    fig.add_artist(plt.Line2D([xx + 0.012], [ly], marker="o", color="#1f3f99", markersize=6 * s_page, markeredgecolor="white"))
    fig.text(xx + 0.022, ly, "Metro station", fontsize=7 * s_page, va="center")
    fig.add_artist(plt.Line2D([xx + 0.092], [ly], marker="o", color="#5b6b7c", markersize=6 * s_page, markeredgecolor="white"))
    fig.text(xx + 0.102, ly, "Train station", fontsize=7 * s_page, va="center")
    fig.add_artist(plt.Line2D([xx + 0.172], [ly], marker="s", color="#c8102e", markersize=7 * s_page, markeredgecolor="white"))
    fig.text(xx + 0.182, ly, "Hospital", fontsize=7 * s_page, va="center")
    fig.add_artist(plt.Line2D([xx + 0.232], [ly], marker="o", color="#c8102e", markersize=6 * s_page, markeredgecolor="white"))
    fig.text(xx + 0.242, ly, "UPA / AMA / pronto-socorro", fontsize=7 * s_page, va="center")

    # scale bar bottom-left inside map, about 1/8 of the map width
    width_km = (x1 - x0) * 111.32 * k
    bar_km = max([v for v in (0.2, 0.5, 1, 2, 5, 10, 20) if v <= width_km / 8] or [0.2])
    bar = bar_km / (111.32 * k)
    bx, by = x0 + (x1 - x0) * 0.03, y0 + (y1 - y0) * 0.015
    ax.plot([bx, bx + bar], [by, by], color="black", lw=2 * s_page, zorder=70, solid_capstyle="butt")
    bar_label = f"{bar_km * 1000:.0f} m" if bar_km < 1 else f"{bar_km:g} km"
    ax.text(bx + bar / 2, by, bar_label + "\n", fontsize=6 * s_page, ha="center", va="bottom", zorder=70)

    plt.rcParams["pdf.fonttype"] = 42
    fig.savefig(out, format="pdf", metadata={"Title": title, "Subject": "Map data © OpenStreetMap contributors (ODbL)"})
    plt.close(fig)
    return n_labels


def main():
    a = parse_args()
    bbox = tuple(float(v) for v in a.bbox.split(","))
    print(f"Reading {a.pbf} …", file=sys.stderr)
    col = collect(a.pbf, bbox)
    nroads = sum(len(v) for v in col.roads.values()) + sum(len(v) for v in col.bridges.values())
    print(f"  roads: {nroads:,}  water/green areas: {len(col.water_paths) + len(col.green_paths) + len(col.forest_paths):,}  "
          f"places: {len(col.places):,}  stations: {len(col.stations):,}", file=sys.stderr)
    print(f"Rendering {a.paper} PDF → {a.pdf} …", file=sys.stderr)
    n = render(col, a.pdf, bbox, a.paper, a.title, street_names=not a.no_street_names)
    print(f"Done ({n:,} street labels).", file=sys.stderr)


if __name__ == "__main__":
    plt.rcParams["pdf.fonttype"] = 42
    main()
