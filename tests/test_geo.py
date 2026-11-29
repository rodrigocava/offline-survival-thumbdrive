from email.message import Message
import io
import json
import math
import os
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit

import pytest

from survival import geo, net

FIXTURES = Path(__file__).parent / "fixtures"
SP_BBOX = [-46.826, -24.008, -46.365, -23.356]


@pytest.fixture
def index():
    return json.loads((FIXTURES / "geofabrik-index.json").read_text())


def test_geocode_shape_and_global_rate_limit(monkeypatch):
    rows = json.loads((FIXTURES / "nominatim-search.json").read_text())
    now = [100.0]
    starts, sleeps, calls = [], [], []

    def sleep(delay):
        sleeps.append(delay)
        now[0] += delay

    def get_json(url, params):
        starts.append(now[0])
        calls.append((url, params))
        return rows

    monkeypatch.setattr(geo, "_last_request", None)
    monkeypatch.setattr(geo.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(geo.time, "sleep", sleep)
    monkeypatch.setattr(geo, "get_json", get_json)
    first = geo.geocode("São Paulo", "pt-BR")
    now[0] += 0.2
    geo.geocode("Campinas")
    now[0] += 2
    geo.geocode("Santos")
    assert starts == [100.0, 101.0, 103.0]
    assert sleeps == pytest.approx([0.8])
    assert calls[0] == (geo.NOMINATIM_URL, {
        "q": "São Paulo", "accept-language": "pt-BR", "format": "jsonv2",
        "limit": 5, "addressdetails": 1,
    })
    assert first[0] == {
        "display_name": rows[0]["display_name"], "lat": -23.5506507,
        "lon": -46.6333824, "bbox": SP_BBOX, "country_code": "BR", "kind": "city",
    }
    assert geo.geocode("  ") == []
    assert len(calls) == 3


def test_geocode_failed_requests_also_throttled(monkeypatch):
    monkeypatch.setattr(geo, "_last_request", None)
    monkeypatch.setattr(geo.time, "monotonic", lambda: 10.0)
    delays = []
    monkeypatch.setattr(geo.time, "sleep", delays.append)

    def fail(*args, **kwargs):
        raise URLError("offline")

    monkeypatch.setattr(geo, "get_json", fail)
    for _ in range(2):
        with pytest.raises(URLError):
            geo.geocode("São Paulo")
    assert delays == [1.0]


def test_region_bbox_padding_and_minimum():
    west, south, east, north = geo.region_bbox([-46.6, -23.5, -46.6, -23.5])
    km_lat = math.pi * 6371.0088 / 180
    assert (north - south) * km_lat == pytest.approx(60)
    assert (east - west) * km_lat * math.cos(math.radians(-23.5)) == pytest.approx(60)
    result = geo.region_bbox(SP_BBOX)
    assert result[0] < SP_BBOX[0] and result[1] < SP_BBOX[1]
    assert result[2] > SP_BBOX[2] and result[3] > SP_BBOX[3]
    assert (SP_BBOX[1] - result[1]) * km_lat == pytest.approx(25)


@pytest.mark.parametrize("bbox", [[179.99, 89.99, 180, 90], [-180, -90, -179.99, -89.99]])
def test_region_bbox_world_edges(bbox):
    west, south, east, north = geo.region_bbox(bbox)
    assert -180 <= west < east <= 180
    assert -90 <= south < north <= 90
    assert west <= bbox[0] <= bbox[2] <= east
    assert south <= bbox[1] <= bbox[3] <= north


@pytest.mark.parametrize("bbox", [[3, 0, 2, 1], [-181, 0, 0, 1], [0, 0, 1, float("nan")]])
def test_invalid_bbox(bbox):
    with pytest.raises(ValueError):
        geo.region_bbox(bbox)


def test_sao_paulo_picks_sudeste(index):
    result = geo.pick_extract(SP_BBOX, index)
    assert result == {
        "id": "sudeste", "name": "Sudeste", "parent": "brazil",
        "pbf_url": "https://download.geofabrik.de/south-america/brazil/sudeste-latest.osm.pbf",
    }
    assert geo.pick_extract(geo.region_bbox(SP_BBOX), index)["id"] == "sudeste"
    assert geo.pick_extract([-60, -30, -40, -20], index)["id"] == "brazil"
    assert geo.pick_extract([-80, -50, -75, -40], index)["id"] == "south-america"
    assert geo.pick_extract([0, 0, 1, 1], index) is None


def rectangle(west, south, east, north):
    return [[west, south], [east, south], [east, north], [west, north], [west, south]]


def feature(identifier, kind, coordinates):
    return {"properties": {"id": identifier, "name": identifier,
                           "urls": {"pbf": "https://example.test/map.pbf"}},
            "geometry": {"type": kind, "coordinates": coordinates}}


def test_hole_centre_and_outer_boundary():
    polygon = feature("with-hole", "Polygon", [rectangle(0, 0, 10, 10), rectangle(4, 4, 6, 6)])
    index = {"features": [polygon]}
    # All corners are inside, but the centre lands in the hole.
    assert geo.pick_extract([1, 1, 9, 9], index) is None
    assert geo.pick_extract([0, 0, 3, 3], index)["id"] == "with-hole"
    # A corner in a hole no longer disqualifies: most of the bbox is still covered.
    assert geo.pick_extract([5, 5, 8, 8], index)["id"] == "with-hole"


def test_border_city_prefers_country_over_continent():
    # Like Buenos Aires: the padded bbox pokes a little into a neighbour (x > 10).
    country = feature("argentina", "Polygon", [rectangle(0, 0, 10, 10)])
    continent = feature("south-america", "Polygon", [rectangle(-50, -50, 50, 50)])
    index = {"features": [continent, country]}
    assert geo.pick_extract([7, 4, 10.5, 7], index)["id"] == "argentina"
    # Mostly outside the country (only the centre inside) → the continent covers it better.
    assert geo.pick_extract([9, 4, 30, 7], index)["id"] == "south-america"


def test_centre_outside_every_extract_returns_none():
    index = {"features": [feature("a", "Polygon", [rectangle(0, 0, 10, 10)])]}
    assert geo.pick_extract([20, 20, 21, 21], index) is None


def test_region_bbox_caps_huge_admin_areas_around_the_point():
    # Tokyo-like: the admin bbox spans ~1000 km of ocean; the city point is at the north edge.
    box = geo.region_bbox([135.8, 20.4, 154.0, 35.9], center=(35.68, 139.76))
    w, s, e, n = box
    assert s < 35.68 < n and w < 139.76 < e
    assert (n - s) * 111.2 < 160


def test_multipolygon_area_and_holes():
    multi = feature("islands", "MultiPolygon", [
        [rectangle(0, 0, 4, 4), rectangle(1, 1, 2, 2)],
        [rectangle(6, 0, 10, 4)],
    ])
    larger = feature("large", "Polygon", [rectangle(-1, -1, 11, 5)])
    index = {"features": [larger, multi]}
    assert geo.pick_extract([7, 1, 9, 3], index)["id"] == "islands"
    assert geo.pick_extract([0.5, 0.5, 2.5, 2.5], index)["id"] == "large"
    # Corners in the two islands are insufficient: the centre lies in the sea.
    assert geo.pick_extract([3, 1, 7, 3], index)["id"] == "large"


def test_load_index_cache_expiry_and_corruption(tmp_path, monkeypatch, index):
    calls = []

    def fetch(url):
        calls.append(url)
        return index

    monkeypatch.setattr(geo, "get_json", fetch)
    path = tmp_path / "nested" / "index.json"
    assert geo.load_index(path) == index
    assert geo.load_index(path) == index
    assert calls == [geo.INDEX_URL]
    stale = geo.time.time() - 30 * 86400 - 1
    os.utime(path, (stale, stale))
    assert geo.load_index(path) == index
    path.write_text("broken JSON")
    assert geo.load_index(path) == index
    assert len(calls) == 3
    assert list(path.parent.iterdir()) == [path]


def test_load_index_failed_refresh_preserves_cache(tmp_path, monkeypatch, index):
    path = tmp_path / "index.json"
    original = json.dumps(index)
    path.write_text(original)
    os.utime(path, (0, 0))

    def fail(url):
        raise URLError("offline")

    monkeypatch.setattr(geo, "get_json", fail)
    with pytest.raises(URLError):
        geo.load_index(path)
    assert path.read_text() == original


def test_country_table_and_language_mapping():
    # 249 ISO country/territory codes plus Kosovo.
    assert len(geo._COUNTRY_LANGUAGES) == 250
    for country in geo._COUNTRY_LANGUAGES:
        languages = geo.languages_for(country)
        assert languages and len(languages) == len(set(languages))
        assert all(len(code) == 2 and geo.to_iso639_3(code) for code in languages)
    assert geo.languages_for("br") == ["pt"]
    assert geo.languages_for("CH") == ["de", "fr", "it", "rm"]
    assert geo.languages_for("unknown") == []
    assert geo.to_iso639_3("pt-BR") == "por"
    assert geo.to_iso639_3("de") == "deu"
    assert geo.to_iso639_3("zh") == "zho"
    assert geo.to_iso639_3("iw") == "heb"
    assert geo.to_iso639_3("xx") is None


@pytest.mark.parametrize("header,country,expected", [
    ("en-US,pt-BR;q=0.9", "BR", "pt"),
    ("de;q=0.4,fr-CH;q=0.9", "CH", "fr"),
    ("fr;q=0,de;q=0.5", "CH", "de"),
    ("fr;q=bad,it;q=0.5", "CH", "it"),
    (["es-MX", "fr-CA", "en"], "CA", "fr"),
    (["en"], "DE", "de"),
    (None, "BR", "pt"),
    ("*", "unknown", "en"),
    ("fr", None, "en"),
])
def test_pick_language(header, country, expected):
    assert geo.pick_language(header, country) == expected


def test_net_get_json_and_url_parameters(monkeypatch):
    headers = Message()
    headers["Content-Type"] = "application/json; charset=utf-8"
    calls = []

    def urlopen(request, timeout):
        calls.append((request, timeout))
        response = io.BytesIO('{"name":"São Paulo"}'.encode())
        response.headers = headers
        return response

    monkeypatch.setattr(net, "urlopen", urlopen)
    assert net.get_json("https://example.test/search?format=json#part", {"q": "São Paulo", "lang": ["pt", "en"]}, 7) == {"name": "São Paulo"}
    request, timeout = calls[0]
    assert timeout == 7
    assert parse_qs(urlsplit(request.full_url).query) == {"format": ["json"], "q": ["São Paulo"], "lang": ["pt", "en"]}
    assert request.header_items() == [("User-agent", net.USER_AGENT)]


@pytest.mark.parametrize("length,expected", [("1234", 1234), (None, None), ("no", None), ("-1", None)])
def test_net_head_size(monkeypatch, length, expected):
    def urlopen(request, timeout):
        assert request.get_method() == "HEAD"
        assert request.get_header("User-agent") == net.USER_AGENT
        response = io.BytesIO()
        response.headers = {} if length is None else {"Content-Length": length}
        return response

    monkeypatch.setattr(net, "urlopen", urlopen)
    assert net.head_size("https://example.test/book.zim") == expected


def test_net_unavailable_head_size(monkeypatch):
    def fail(*args, **kwargs):
        raise URLError("offline")

    monkeypatch.setattr(net, "urlopen", fail)
    assert net.head_size("https://example.test/book.zim") is None
