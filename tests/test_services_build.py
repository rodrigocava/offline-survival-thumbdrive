"""Offline integration tests: fixtures are real PBFs, not mocked osmium objects."""
import json
from pathlib import Path
import subprocess
import sys
from datetime import date

import osmium
import pytest


# pytest's entry point need not put the repository root on sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline import services  # noqa: E402


class PBF:
    def __init__(self):
        self.nodes, self.ways, self.relations = [], [], []

    def node(self, lon, lat, **tags):
        ident = len(self.nodes) + 1
        self.nodes.append(osmium.osm.mutable.Node(id=ident, location=(lon, lat), tags=tags))
        return ident

    def way(self, points, **tags):
        refs = [self.node(*point) for point in points]
        if points[0] == points[-1]:
            refs[-1] = refs[0]
        ident = len(self.ways) + 1
        self.ways.append(osmium.osm.mutable.Way(id=ident, nodes=refs, tags=tags))
        return ident

    def rectangle(self, w, s, e, n, **tags):
        return self.way([(w, s), (e, s), (e, n), (w, n), (w, s)], **tags)

    def relation(self, members, **tags):
        self.relations.append(osmium.osm.mutable.Relation(
            id=len(self.relations) + 1, members=members, tags=tags))

    def write(self, path, timestamp="2024-02-03T12:00:00Z"):
        header = osmium.io.Header()
        if timestamp:
            header.set("osmosis_replication_timestamp", timestamp)
        with osmium.SimpleWriter(path, header=header) as writer:
            for obj in self.nodes + self.ways + self.relations:
                writer.add(obj)
        return path


@pytest.fixture
def region(tmp_path):
    p = PBF()
    # The admin-8 centroid lies outside the output bbox; it must still be used as context.
    for level, bounds in ((6, (19.5, 9.5, 20.4, 10.4)),
                          (7, (19.6, 9.6, 20.14, 10.3)),
                          (8, (19.7, 9.7, 20.08, 10.25))):
        ring = p.rectangle(*bounds)
        p.relation([("w", ring, "outer")], type="boundary", boundary="administrative",
                   admin_level=str(level), name=f"City {level}")
    broad = p.rectangle(20.005, 10.005, 20.10, 10.10)
    p.relation([("w", broad, "outer")], type="multipolygon", place="suburb", name="Broad suburb")
    outer = p.rectangle(20.02, 10.02, 20.06, 10.06)
    hole = p.rectangle(20.04, 10.04, 20.05, 10.05)
    island = p.rectangle(20.08, 10.08, 20.09, 10.09)
    p.relation([("w", outer, "outer"), ("w", hole, "inner"), ("w", island, "outer")],
               type="multipolygon", place="neighbourhood", name="Small neighbourhood")
    # Node + polygon duplicates, with case/accent/punctuation variations and merged flags.
    p.node(20.03, 10.03, amenity="pharmacy", name="Santé Pharmacy",
           **{"opening_hours": "24/7", "addr:street": "Rue Test", "addr:housenumber": "12",
              "addr:postcode": "12345", "contact:phone": "+33 123"})
    p.rectangle(20.0301, 10.0301, 20.0303, 10.0303, amenity="pharmacy", name="SANTE--pharmacy")
    p.node(20.07, 10.03, amenity="pharmacy", name="Santé Pharmacy")  # >300 m, kept
    p.node(20.031, 10.031, amenity="hospital", name="General Hospital")
    p.node(20.032, 10.032, amenity="hospital", name="Emergency Hospital", emergency="yes")
    p.node(20.033, 10.033, healthcare="doctor", name="Family Doctor")
    p.node(20.034, 10.034, amenity="fire_station", name="Fire")
    p.node(20.035, 10.035, amenity="police", name="Police")
    p.node(20.036, 10.036, office="government", government="civil_protection", name="Civil office")
    p.node(20.037, 10.037, emergency="office", name="Emergency office")
    p.node(20.038, 10.038, social_facility="shelter", name="Shelter")
    p.node(20.039, 10.039, amenity="drinking_water", name="Water")
    p.node(20.045, 10.045, amenity="clinic", name="Hole Clinic")
    p.node(20.085, 10.085, amenity="clinic", name="Island Clinic")
    p.node(20.12, 10.15, amenity="clinic", name="Level seven")
    p.node(20.16, 10.15, amenity="clinic", name="Level six")
    p.node(20.18, 10.18, place="quarter", name="Node quarter")
    p.node(20.185, 10.185, amenity="clinic", name="Nearest quarter")
    p.node(20.11, 10.19, amenity="clinic", name="Too far from quarter")
    p.node(20.2, 10.2, amenity="drinking_water", name="On bbox edge")
    p.node(20.201, 10.1, amenity="pharmacy", name="Outside node")
    p.node(21, 11, place="town", name="Outside town")
    p.node(20.11, 10.18, place="hamlet", name="Hamlet")
    p.node(20.13, 10.13, place="village", name="Village")
    p.rectangle(20.24, 10.01, 20.26, 10.03, amenity="hospital", name="Outside way")
    # An intersecting polygon whose centroid is outside is not a POI in this bbox.
    p.rectangle(20.19, 10.08, 20.23, 10.10, amenity="hospital", name="Crossing way")
    relation_poi = p.rectangle(20.11, 10.11, 20.112, 10.112)
    p.relation([("w", relation_poi, "outer")], type="multipolygon", amenity="hospital", name="Relation hospital")
    out_area = p.rectangle(20.23, 10.12, 20.25, 10.14)
    p.relation([("w", out_area, "outer")], type="multipolygon", place="suburb", name="Outside area")
    # Named minor roads are retained only if no regular way exists for this (name, area).
    p.way([(20.021, 10.021), (20.022, 10.022), (20.023, 10.023)], highway="path", name="Main Street")
    p.way([(20.03, 10.025), (20.031, 10.026), (20.032, 10.027)], highway="residential", name="Main Street")
    p.way([(20.032, 10.027), (20.033, 10.028)], highway="residential", name="Main Street")
    p.way([(20.07, 10.025), (20.071, 10.026)], highway="residential", name="Main Street")
    p.way([(20.13, 10.15), (20.131, 10.151)], highway="footway", name="Only Footway")
    p.way([(20.13, 10.16), (20.131, 10.161)], highway="path")  # unnamed
    p.way([(20.21, 10.15), (20.22, 10.15)], highway="residential", name="Outside street")
    return p.write(tmp_path / "region.osm.pbf")


def test_build_schema_categories_geometry_and_dedup(region, tmp_path):
    target = tmp_path / "maps" / "services.json"
    messages = []
    stats = services.build(region, (20, 10, 20.2, 10.2), target, "pt", log=messages.append)
    data = json.loads(target.read_text())
    assert set(data) == {"data_date", "generated", "bbox", "lang", "categories", "fields", "services", "places", "streets"}
    assert data["data_date"] == "03/02/2024"
    assert data["generated"] == date.today().isoformat()
    assert data["bbox"] == [20, 10, 20.2, 10.2]
    assert data["lang"] == "pt"
    assert data["categories"]["pharmacy"] == "Farmácias"
    assert tuple(data["categories"]) == services.KEYS
    assert all(stats["categories"][key] > 0 for key in services.KEYS)
    assert data["fields"] == {
        "services": ["cat", "name", "lat", "lon", "address", "bairro", "phone", "flags", "grid_A0", "grid_A1", "city"],
        "places": ["name", "lat", "lon", "kind"], "streets": ["name", "lat", "lon", "bairro", "city"]}
    for kind, lat, lon in (("services", 2, 3), ("places", 1, 2), ("streets", 1, 2)):
        assert stats[kind] == len(data[kind])
        for row in data[kind]:
            assert len(row) == len(data["fields"][kind])
            assert 20 <= row[lon] <= 20.2 and 10 <= row[lat] <= 10.2
            assert row[lat] == round(row[lat], 5) and row[lon] == round(row[lon], 5)
    rows = {row[1]: row for row in data["services"]}
    pharmacy = [row for row in data["services"] if services._norm(row[1]) == "sante pharmacy"]
    assert len(pharmacy) == 2
    first = pharmacy[0]
    assert first[4:7] == ["Rue Test, 12 12345", "Small neighbourhood", "+33 123"]
    assert first[7:11] == [["24h"], "", "", "City 8"]
    assert rows["General Hospital"][0] == "hospital"
    assert rows["Emergency Hospital"][0] == "urgent"
    assert rows["Emergency Hospital"][7] == ["emergency"]
    assert rows["Hole Clinic"][5] == "Broad suburb"
    assert rows["Island Clinic"][5] == "Small neighbourhood"
    assert rows["Level seven"][10] == "City 7"
    assert rows["Level six"][10] == "City 6"
    assert rows["Nearest quarter"][5] == "Node quarter"
    assert rows["Too far from quarter"][5] == ""
    assert rows["Relation hospital"][0] == "hospital"
    assert not any(name in rows for name in ("Outside node", "Outside way", "Crossing way"))
    assert stats["duplicates_removed"] == 1
    names = {row[0] for row in data["places"]}
    assert {"Broad suburb", "Small neighbourhood", "Hamlet", "Village"} <= names
    assert "Outside area" not in names and "Outside town" not in names
    main = [row for row in data["streets"] if row[0] == "Main Street"]
    assert len(main) == 2
    assert next(row for row in main if row[3] == "Small neighbourhood")[1:3] == [10.026, 20.031]
    assert {row[0] for row in data["streets"]} == {"Main Street", "Only Footway"}
    assert "\n" not in target.read_text() and '": ' not in target.read_text()
    assert len(messages) >= 3


@pytest.mark.parametrize("name", ["Urgences", "Urgencias", "Emergency", "Pronto-socorro", "UPA Central", "Notaufnahme", "Pronto soccorso"])
def test_urgent_names(name):
    assert services._category({"amenity": "clinic", "name": name}) == "urgent"


@pytest.mark.parametrize("tags,expected", [
    ({"healthcare": "clinic"}, "ubs"), ({"amenity": "doctors"}, "ubs"),
    ({"amenity": "hospital", "emergency": "yes"}, "urgent"),
    ({"office": "government", "name": "Protection civile"}, "civil"),
    ({"office": "government", "government": "civil_defence"}, "civil"),
    ({"emergency": "assembly_point"}, "shelter"),
    ({"amenity": "shelter", "shelter_type": "emergency"}, "shelter"),
    ({"amenity": "water_point"}, "water"), ({"emergency": "water_point"}, "water"),
    ({"amenity": "shelter", "shelter_type": "picnic_shelter"}, None),
    ({"office": "government", "government": "tax"}, None),
    ({"amenity": "restaurant", "healthcare": "hospital", "name": "A Toca Restaurante"}, None),   # real OSM mistake
    ({"amenity": "hospital", "healthcare": "hospital"}, "hospital"),
    ({"amenity": "veterinary", "healthcare": "clinic"}, None),
    ({"amenity": "university", "healthcare": "clinic"}, "ubs"),                                  # teaching clinic
])
def test_generic_categories(tags, expected):
    assert services._category(tags) == expected


@pytest.mark.parametrize("lang", ["en", "pt", "es", "fr", "de", "it", "unknown"])
def test_localization_and_nearest_city(tmp_path, lang):
    p = PBF()
    p.node(-1, 52, amenity="pharmacy", name="Chemist", opening_hours="Mo-Su 00:00-24:00")
    p.node(-.99, 52, place="town", name="Nearest town")
    p.node(-.5, 52, place="city", name="Far city")
    # Outside output bbox, but within 3 km of the POI.
    p.node(-1.01, 52, place="neighbourhood", name="Nearby area")
    target = tmp_path / "services.json"
    services.build(p.write(tmp_path / "test.pbf", timestamp=None), (-1.001, 51.99, -.9, 52.01), target, lang, log=lambda _: None)
    data = json.loads(target.read_text())
    actual = lang if lang in services.LABELS else "en"
    assert data["lang"] == actual
    assert data["categories"] == dict(zip(services.KEYS, services.LABELS[actual]))
    assert data["data_date"] == date.today().strftime("%d/%m/%Y")
    assert data["services"][0][5] == "Nearby area"
    assert data["services"][0][10] == "Nearest town"
    assert data["services"][0][7] == []
    assert "Nearby area" not in {row[0] for row in data["places"]}


def test_atomic_failure_preserves_existing_file(region, tmp_path, monkeypatch):
    target = tmp_path / "services.json"
    target.write_text("old output")

    def fail(*args):
        raise OSError("replace failed")

    monkeypatch.setattr(services.os, "replace", fail)
    with pytest.raises(OSError, match="replace failed"):
        services.build(region, (20, 10, 20.2, 10.2), target, log=lambda _: None)
    assert target.read_text() == "old output"
    assert not list(tmp_path.glob(".services.json.*.tmp"))


def test_cli(region, tmp_path):
    target = tmp_path / "cli.json"
    run = subprocess.run([sys.executable, str(Path(services.__file__)), str(region), str(target),
                          "--bbox=20,10,20.2,10.2", "--lang", "es"], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert json.loads(target.read_text())["lang"] == "es"
    assert "Categories:" in run.stdout


@pytest.mark.parametrize("bbox", [(0, 0, 0, 1), (0, 0, 1), (0, 0, float("nan"), 1), (-181, 0, 1, 1)])
def test_invalid_bbox(tmp_path, bbox):
    with pytest.raises(ValueError, match="bbox"):
        services.build(tmp_path / "absent.pbf", bbox, tmp_path / "out.json")
