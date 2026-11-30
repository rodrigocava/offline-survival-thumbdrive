#!/usr/bin/env python3
"""Build the offline assistant's services.json from any OSM PBF, without network access.

    python pipeline/services.py region.osm.pbf out.json --bbox=W,S,E,N --lang pt

Requires pyosmium 4 at build time; the generated directory needs no Python packages.
Boundary geometry may extend outside the requested bbox, but output points never do.
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime
import gc
import json
import math
import os
from pathlib import Path
import re
import tempfile
import time
import unicodedata

import osmium
import osmium.filter


KEYS = ("hospital", "urgent", "ubs", "pharmacy", "fire", "police", "civil", "shelter", "water")
LABELS = {
    "en": ("Hospitals", "Urgent care", "Clinics and health posts", "Pharmacies", "Fire stations",
           "Police", "Civil protection", "Shelters and assembly points", "Drinking water"),
    "pt": ("Hospitais", "Urgência", "Clínicas e postos de saúde", "Farmácias", "Bombeiros",
           "Polícia", "Defesa Civil", "Abrigos e pontos de encontro", "Água potável"),
    "es": ("Hospitales", "Urgencias", "Clínicas y centros de salud", "Farmacias", "Bomberos",
           "Policía", "Protección Civil", "Refugios y puntos de encuentro", "Agua potable"),
    "fr": ("Hôpitaux", "Urgences", "Cliniques et centres de santé", "Pharmacies", "Pompiers",
           "Police", "Protection civile", "Refuges et points de rassemblement", "Eau potable"),
    "de": ("Krankenhäuser", "Notfallversorgung", "Kliniken und Arztpraxen", "Apotheken", "Feuerwehr",
           "Polizei", "Katastrophenschutz", "Notunterkünfte und Sammelplätze", "Trinkwasser"),
    "it": ("Ospedali", "Pronto soccorso", "Cliniche e ambulatori", "Farmacie", "Vigili del fuoco",
           "Polizia", "Protezione civile", "Rifugi e punti di raccolta", "Acqua potabile"),
}
FIELDS = {
    "services": ["cat", "name", "lat", "lon", "address", "bairro", "phone", "flags", "grid_A0", "grid_A1", "city"],
    "places": ["name", "lat", "lon", "kind"],
    "streets": ["name", "lat", "lon", "bairro", "city"],
}
AREA_KINDS = {"suburb", "neighbourhood", "quarter"}
CITY_KINDS = {"city", "town", "village"}
PLACE_KINDS = AREA_KINDS | CITY_KINDS | {"hamlet"}
MINOR_ROADS = {"footway", "path", "service", "track", "steps"}
CANDIDATE_KEYS = ("amenity", "healthcare", "social_facility", "emergency", "office", "place", "boundary", "highway", "water_point")
# amenity values that contradict a healthcare=* tag (real OSM mistakes: a restaurant tagged hospital, a vet tagged clinic).
# Schools and universities stay: teaching clinics are real clinics.
NOT_HEALTH = {"restaurant", "cafe", "fast_food", "bar", "pub", "food_court", "ice_cream", "biergarten",
              "veterinary", "marketplace", "fuel", "parking", "bank", "place_of_worship"}
URGENT = re.compile(r"\b(?:urgenc\w*|urgencias?|emergency|urgent\w*|pronto\s+(?:socorro|soccorso|atendimento)|upa|notaufnahme|notfall\w*)\b")


def _norm(value):
    value = unicodedata.normalize("NFKD", value.casefold())
    return " ".join("".join(c if c.isalnum() else " " for c in value
                            if not unicodedata.combining(c)).split())


def _category(tags):
    amenity, healthcare = tags.get("amenity"), tags.get("healthcare")
    if amenity in NOT_HEALTH:
        healthcare = None
    hospital = amenity == "hospital" or healthcare == "hospital"
    clinic = amenity in {"clinic", "doctors", "health_post"} or healthcare in {
        "clinic", "doctor", "doctors", "health_post", "centre", "health_centre"}
    if hospital or clinic:
        if tags.get("emergency") == "yes" or URGENT.search(_norm(tags.get("name", ""))):
            return "urgent"
        return "hospital" if hospital else "ubs"
    if amenity == "pharmacy" or healthcare == "pharmacy":
        return "pharmacy"
    if amenity == "fire_station" or tags.get("emergency") == "fire_station":
        return "fire"
    if amenity == "police" or tags.get("police") == "station":
        return "police"
    if tags.get("social_facility") == "shelter" or tags.get("emergency") == "assembly_point" or (
            amenity == "shelter" and tags.get("shelter_type") == "emergency"):
        return "shelter"
    if amenity in {"drinking_water", "water_point"} or tags.get("emergency") == "water_point" or (
            tags.get("water_point") not in {None, "no"}):
        return "water"
    civil_tags = " ".join(_norm(f"{key} {value}") for key, value in tags.items())
    civil = any(word in civil_tags for word in (
        "civil protection", "civil defence", "civil defense", "defesa civil", "proteccion civil",
        "protection civile", "protezione civile", "katastrophenschutz", "zivilschutz", "emergency management"))
    if (tags.get("emergency") in {"office", "emergency_office", "disaster_response", "civil_protection"}
            or tags.get("office") in {"emergency", "civil_protection"}
            or tags.get("office") == "government" and civil):
        return "civil"
    return None


def _inside(point, bbox):
    return bbox[0] <= point[0] <= bbox[2] and bbox[1] <= point[1] <= bbox[3]


def _bounds(points):
    return (min(p[0] for p in points), min(p[1] for p in points),
            max(p[0] for p in points), max(p[1] for p in points))


def _intersects(a, b):
    return a[0] <= b[2] and a[2] >= b[0] and a[1] <= b[3] and a[3] >= b[1]


def _ring_measure(ring):
    # Translate first to avoid cancellation for small buildings at large coordinates.
    ox, oy = ring[0]
    cross_sum = cx = cy = 0.0
    for (x, y), (u, v) in zip(ring, ring[1:]):
        x, y, u, v = x - ox, y - oy, u - ox, v - oy
        cross = x * v - u * y
        cross_sum += cross
        cx += (x + u) * cross
        cy += (y + v) * cross
    if abs(cross_sum) < 1e-18:
        return 0.0, ring[0]
    return abs(cross_sum) / 2, (ox + cx / (3 * cross_sum), oy + cy / (3 * cross_sum))


def _line_centroid(points):
    scale = math.cos(math.radians(points[0][1]))
    total = xsum = ysum = 0.0
    for a, b in zip(points, points[1:]):
        length = math.hypot((b[0] - a[0]) * scale, b[1] - a[1])
        total += length
        xsum += (a[0] + b[0]) / 2 * length
        ysum += (a[1] + b[1]) / 2 * length
    return (xsum / total, ysum / total) if total else points[0]


class _Ring:
    """Index edges by latitude so a long municipal border is cheap to query."""
    def __init__(self, points):
        self.bbox = _bounds(points)
        self.n = max(1, min(256, len(points) // 8))
        self.step = (self.bbox[3] - self.bbox[1]) / self.n or 1
        self.bands = [[] for _ in range(self.n)]
        for a, b in zip(points, points[1:]):
            for band in range(self.band(min(a[1], b[1])), self.band(max(a[1], b[1])) + 1):
                self.bands[band].append((a, b))

    def band(self, lat):
        return max(0, min(self.n - 1, int((lat - self.bbox[1]) / self.step)))


def _in_ring(point, ring):
    if not _inside(point, ring.bbox):
        return False
    x, y = point
    inside = False
    for (a, b), (c, d) in ring.bands[ring.band(y)]:
        # Include the boundary itself, without treating an edge's infinite line as inside.
        cross = (x - a) * (d - b) - (y - b) * (c - a)
        if abs(cross) <= 1e-12 and min(a, c) <= x <= max(a, c) and min(b, d) <= y <= max(b, d):
            return True
        if (b > y) != (d > y) and x < (c - a) * (y - b) / (d - b) + a:
            inside = not inside
    return inside


@dataclass
class _Polygon:
    name: str
    level: int
    parts: list
    bbox: tuple
    size: float

    def contains(self, point):
        return _inside(point, self.bbox) and any(
            _inside(point, bounds) and _in_ring(point, outer)
            and not any(_in_ring(point, hole) for hole in holes)
            for outer, holes, bounds in self.parts)


class _PolygonIndex:
    """Uniform grid of bbox candidates; polygons sorted by specificity once, not per query."""
    def __init__(self, polygons, bbox, cities=False):
        self.bbox = bbox
        self.n = max(1, min(128, math.ceil(math.sqrt(len(polygons) * 4))))
        self.dx = (bbox[2] - bbox[0]) / self.n
        self.dy = (bbox[3] - bbox[1]) / self.n
        self.cells = defaultdict(list)
        for polygon in sorted(polygons, key=lambda p: (-p.level if cities else 0, p.size)):
            lo = self.cell((max(bbox[0], polygon.bbox[0]), max(bbox[1], polygon.bbox[1])))
            hi = self.cell((min(bbox[2], polygon.bbox[2]), min(bbox[3], polygon.bbox[3])))
            for x in range(lo[0], hi[0] + 1):
                for y in range(lo[1], hi[1] + 1):
                    self.cells[x, y].append(polygon)

    def cell(self, point):
        return (max(0, min(self.n - 1, int((point[0] - self.bbox[0]) / self.dx))),
                max(0, min(self.n - 1, int((point[1] - self.bbox[1]) / self.dy))))

    def find(self, point):
        for polygon in self.cells.get(self.cell(point), ()):
            if polygon.contains(point):
                return polygon.name
        return ""


def _xyz(point):
    lon, lat = map(math.radians, point)
    return (6371 * math.cos(lat) * math.cos(lon), 6371 * math.cos(lat) * math.sin(lon), 6371 * math.sin(lat))


def _distance(a, b):
    chord = math.dist(_xyz(a), _xyz(b))
    return 12742 * math.asin(min(1, chord / 12742))


class _Nearest:
    """Balanced 3-D kd-tree. Chord and great-circle distances have the same ordering."""
    def __init__(self, points):
        def tree(items, depth=0):
            if not items:
                return None
            axis = depth % 3
            items.sort(key=lambda p: p[0][axis])
            mid = len(items) // 2
            return (items[mid], axis, tree(items[:mid], depth + 1), tree(items[mid + 1:], depth + 1))
        self.root = tree([(_xyz(point), name) for point, name in points])

    def find(self, point, limit=math.inf):
        query = _xyz(point)
        best = [2 * 6371 * math.sin(limit / 12742) if math.isfinite(limit) else math.inf, ""]

        def visit(node):
            if node is None:
                return
            (coords, name), axis, left, right = node
            distance = math.dist(query, coords)
            if distance <= best[0]:
                best[:] = distance, name
            delta = query[axis] - coords[axis]
            near, far = (left, right) if delta < 0 else (right, left)
            visit(near)
            if abs(delta) <= best[0]:
                visit(far)
        visit(self.root)
        return best[1]


def _area_geometry(obj):
    parts, weights = [], []
    for outer in obj.outer_rings():
        ring = [(n.lon, n.lat) for n in outer]
        if len(ring) < 4:
            continue
        holes = [[(n.lon, n.lat) for n in hole] for hole in obj.inner_rings(outer)]
        parts.append((_Ring(ring), [_Ring(hole) for hole in holes], _bounds(ring)))
        weights.append(_ring_measure(ring))
        weights.extend((-size, center) for size, center in map(_ring_measure, holes))
    if not parts:
        return None
    bounds = (min(p[2][0] for p in parts), min(p[2][1] for p in parts),
              max(p[2][2] for p in parts), max(p[2][3] for p in parts))
    total = sum(size for size, _ in weights)
    center = (sum(size * p[0] for size, p in weights) / total,
              sum(size * p[1] for size, p in weights) / total) if total > 0 else (bounds[0], bounds[1])
    return parts, bounds, total, center


def _dedupe(services):
    # Spatial hash on Earth-centred coordinates handles high latitudes and the date line.
    cells = defaultdict(list)
    kept = []
    for row in services:
        point = row[3], row[2]
        cell = tuple(math.floor(v / .3) for v in _xyz(point))
        key = row[0], _norm(row[1])
        duplicate = None
        for x in range(cell[0] - 1, cell[0] + 2):
            for y in range(cell[1] - 1, cell[1] + 2):
                for z in range(cell[2] - 1, cell[2] + 2):
                    for other in cells.get((key, x, y, z), ()):
                        if _distance(point, (other[3], other[2])) <= .3:
                            duplicate = other
                            break
        if duplicate is not None:
            duplicate[7] = list(dict.fromkeys(duplicate[7] + row[7]))
            for i in (4, 6):
                duplicate[i] = duplicate[i] or row[i]
        else:
            kept.append(row)
            cells[key, *cell].append(row)
    return kept


def build(pbf: Path, bbox: tuple[float, float, float, float], out_json: Path,
          lang: str = "en", log=print) -> dict:
    """Stream candidates, enrich against indexed boundaries, and atomically write JSON.

    Stats contain services/places/streets counts, per-category counts, candidate count,
    duplicates removed and elapsed seconds. Unsupported languages fall back to English.
    A disk-backed sparse node cache avoids allocating a country-sized Python node map.
    """
    started = time.perf_counter()
    bbox = tuple(bbox)
    if (len(bbox) != 4 or not all(math.isfinite(v) for v in bbox)
            or not -180 <= bbox[0] < bbox[2] <= 180 or not -90 <= bbox[1] < bbox[3] <= 90):
        raise ValueError("bbox must be W,S,E,N with -180 <= W < E <= 180 and -90 <= S < N <= 90")
    pbf, out_json = Path(pbf), Path(out_json)
    lang = lang if lang in LABELS else "en"
    categories = dict(zip(KEYS, LABELS[lang]))
    services, places, streets = [], [], []
    area_polygons, city_polygons, area_nodes, city_nodes = [], [], [], []
    candidates = 0

    def add_point(point, tags, cat, place_kind, place_node=False):
        lon, lat = point
        name = tags.get("name", "")
        if place_node and name:
            if place_kind in CITY_KINDS:
                city_nodes.append((point, name))
            elif place_kind in AREA_KINDS:
                # Retain context just beyond the bbox for nearest-place fallback.
                dx = 3 / (111.195 * max(.001, math.cos(math.radians(lat))))
                if _inside(point, (bbox[0] - dx, bbox[1] - .027, bbox[2] + dx, bbox[3] + .027)):
                    area_nodes.append((point, name))
        if not _inside(point, bbox):
            return
        if name and place_kind in PLACE_KINDS:
            places.append([name, lat, lon, place_kind])
        if cat:
            address = ", ".join(filter(None, (tags.get("addr:street"), tags.get("addr:housenumber"))))
            if tags.get("addr:postcode"):
                address = " ".join(filter(None, (address, tags["addr:postcode"])))
            flags = []
            if tags.get("opening_hours") == "24/7":
                flags.append("24h")
            if tags.get("emergency") == "yes" and (tags.get("amenity") == "hospital" or tags.get("healthcare") == "hospital"):
                flags.append("emergency")
            services.append([cat, name or categories[cat], lat, lon, address, "",
                             tags.get("phone") or tags.get("contact:phone", ""), flags, "", "", ""])

    log(f"Reading {pbf} (bbox {','.join(map(str, bbox))}, language {lang})")
    # ignore_cleanup_errors: on Windows the node-location file can stay mapped until the osmium objects
    # are collected; a leftover file in %TEMP% must not fail the whole build (WinError 32, seen on Windows 11).
    with tempfile.TemporaryDirectory(prefix="services-osm-", ignore_cleanup_errors=True) as scratch:
        processor = (osmium.FileProcessor(pbf)
                     .with_locations(storage=f"sparse_file_array,{scratch}/locations")
                     .with_areas(osmium.filter.KeyFilter(*(key for key in CANDIDATE_KEYS if key != "highway")))
                     .with_filter(osmium.filter.KeyFilter(*CANDIDATE_KEYS)))
        stamp = processor.header.get("osmosis_replication_timestamp")
        try:
            data_date = datetime.fromisoformat(stamp.replace("Z", "+00:00")).date()
        except (ValueError, TypeError):
            data_date = date.today()
        for obj in processor:
            candidates += 1
            if candidates % 100000 == 0:
                log(f"  {candidates:,} candidates, {len(services):,} services, {len(streets):,} street segments ({time.perf_counter() - started:.1f}s)")
            if obj.is_relation():
                continue
            tags = dict(obj.tags)
            kind = tags.get("place")
            cat = _category(tags) if any(key in tags for key in CANDIDATE_KEYS[:5]) or "water_point" in tags else None
            if obj.is_node():
                if obj.location.valid() and (cat or kind in PLACE_KINDS):
                    add_point((obj.lon, obj.lat), tags, cat, kind, place_node=True)
            elif obj.is_way():
                road = bool(tags.get("highway") and tags.get("name"))
                if not cat and not road:
                    continue
                try:
                    points = [(n.lon, n.lat) for n in obj.nodes]
                except osmium.InvalidLocationError:
                    continue
                if not points or not _intersects(_bounds(points), bbox):
                    continue
                line_center = _line_centroid(points)
                center = (_ring_measure(points)[1] if len(points) >= 4 and points[0] == points[-1]
                          and tags.get("area") != "no" else line_center)
                if cat:
                    add_point(center, tags, cat, None)
                middle = points[len(points) // 2]
                if road and _inside(line_center, bbox) and _inside(middle, bbox):
                    streets.append([tags["name"], middle[1], middle[0], "", "", tags["highway"] in MINOR_ROADS])
            elif obj.is_area():
                level = tags.get("admin_level")
                boundary = tags.get("boundary") == "administrative" and level in {"8", "7", "6"}
                local = kind in AREA_KINDS
                if not (boundary or local or kind in PLACE_KINDS or cat and not obj.from_way()):
                    continue
                try:
                    geometry = _area_geometry(obj)
                except osmium.InvalidLocationError:
                    continue
                if geometry is None:
                    continue
                parts, bounds, size, center = geometry
                if _intersects(bounds, bbox) and tags.get("name"):
                    polygon = _Polygon(tags["name"], int(level) if boundary else 0, parts, bounds, size)
                    if local:
                        area_polygons.append(polygon)
                    if boundary:
                        city_polygons.append(polygon)
                # Closed service ways were already handled; relation areas are new.
                add_point(center, tags, cat if not obj.from_way() else None, kind)
        # Release the memory mapping before TemporaryDirectory removes its file (Windows too):
        # the last `obj` and reference cycles also keep the location index alive.
        obj = None
        del processor
        gc.collect()

    log(f"Indexing {len(area_polygons):,} local and {len(city_polygons):,} municipal boundaries")
    areas = _PolygonIndex(area_polygons, bbox)
    cities = _PolygonIndex(city_polygons, bbox, cities=True)
    nearby_areas, nearby_cities = _Nearest(area_nodes), _Nearest(city_nodes)

    def locate(point):
        return (areas.find(point) or nearby_areas.find(point, 3),
                cities.find(point) or nearby_cities.find(point))

    raw_services = len(services)
    services = _dedupe(services)
    for row in services:
        row[5], row[10] = locate((row[3], row[2]))
    street_rows = {}
    for row in streets:
        row[3], row[4] = locate((row[2], row[1]))
        key = row[0], row[3]
        previous = street_rows.get(key)
        if previous is None or previous[5] and not row[5]:
            street_rows[key] = row
    streets = [row[:5] for row in street_rows.values()]
    places = list({tuple(row): row for row in places}.values())
    for rows, lat, lon in ((services, 2, 3), (places, 1, 2), (streets, 1, 2)):
        for row in rows:
            row[lat], row[lon] = round(row[lat], 5), round(row[lon], 5)
    result = {"data_date": data_date.strftime("%d/%m/%Y"), "generated": date.today().isoformat(),
              "bbox": list(bbox), "lang": lang, "categories": categories, "fields": FIELDS,
              "services": services, "places": places, "streets": streets}
    out_json.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=out_json.parent,
                                         prefix=f".{out_json.name}.", suffix=".tmp", delete=False) as stream:
            temporary = stream.name
            json.dump(result, stream, ensure_ascii=False, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, out_json)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)
    counts = Counter(row[0] for row in services)
    stats = {"services": len(services), "places": len(places), "streets": len(streets),
             "categories": {key: counts[key] for key in KEYS}, "candidates": candidates,
             "duplicates_removed": raw_services - len(services), "seconds": time.perf_counter() - started}
    log(f"Wrote {out_json}: {stats['services']:,} services, {stats['places']:,} places, {stats['streets']:,} streets in {stats['seconds']:.2f}s")
    log("Categories: " + ", ".join(f"{key}={counts[key]}" for key in KEYS))
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pbf", type=Path)
    parser.add_argument("out_json", type=Path)
    parser.add_argument("--bbox", required=True, help="W,S,E,N (use --bbox=W,S,E,N for negative coordinates)")
    parser.add_argument("--lang", default="en")
    args = parser.parse_args()
    try:
        bbox = tuple(float(value) for value in args.bbox.split(","))
        build(args.pbf, bbox, args.out_json, args.lang)
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
