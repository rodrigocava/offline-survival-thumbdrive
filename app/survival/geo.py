"""Place lookup, covering map extracts, and offline language defaults."""

import json
import math
from pathlib import Path
import threading
import time

from .net import get_json

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
INDEX_URL = "https://download.geofabrik.de/index-v1.json"
_request_lock = threading.Lock()
_last_request = None


def geocode(query, lang="en"):
    """Search Nominatim; request starts are serialized at least one second apart."""
    global _last_request
    if not query.strip():
        return []
    with _request_lock:
        if _last_request is not None:
            delay = 1.0 - (time.monotonic() - _last_request)
            if delay > 0:
                time.sleep(delay)
        _last_request = time.monotonic()
        rows = get_json(NOMINATIM_URL, params={
            "format": "jsonv2", "limit": 5, "addressdetails": 1,
            "q": query, "accept-language": lang,
        })
    results = []
    for row in rows:
        try:
            south, north, west, east = map(float, row["boundingbox"])
            results.append({
                "display_name": row["display_name"],
                "lat": float(row["lat"]), "lon": float(row["lon"]),
                "bbox": [west, south, east, north],
                "country_code": row.get("address", {}).get("country_code", "").upper(),
                "kind": row.get("addresstype") or row.get("type", ""),
            })
        except (KeyError, TypeError, ValueError):
            continue
    return results


def _bbox(bbox):
    west, south, east, north = map(float, bbox)
    if not all(math.isfinite(x) for x in (west, south, east, north)):
        raise ValueError("bbox coordinates must be finite")
    if not (-180 <= west <= east <= 180 and -90 <= south <= north <= 90):
        raise ValueError("bbox must be [west, south, east, north] within world bounds")
    return west, south, east, north


def _bounded_interval(centre, span, limit):
    span = min(span, 2 * limit)
    low = max(-limit, min(centre - span / 2, limit - span))
    return low, low + span


def region_bbox(bbox, pad_km=25, min_km=60, max_km=150, center=None):
    """Pad each side, ensuring a minimum approximate width/height in kilometres.

    Longitude distance uses the midpoint latitude. Bounds shift inward at the
    world edges to preserve the requested span where possible; no wrapping bbox
    is produced. Antimeridian-crossing input must first be split by the caller.
    """
    west, south, east, north = _bbox(bbox)
    if not all(math.isfinite(x) and x >= 0 for x in (pad_km, min_km, max_km)):
        raise ValueError("padding and minimum size must be finite and nonnegative")
    lat = (south + north) / 2
    km_lat = math.pi * 6371.0088 / 180
    km_lon = km_lat * max(abs(math.cos(math.radians(lat))), 1e-12)
    cx, cy = (west + east) / 2, lat
    if (east - west) * km_lon > max_km or (north - south) * km_lat > max_km:
        # Huge admin areas (Tokyo's bbox reaches its Pacific islands): centre a capped box on
        # the geocoded point instead, since the bbox centre may be in the ocean.
        if center is not None:
            cy, cx = float(center[0]), float(center[1])
            km_lon = km_lat * max(abs(math.cos(math.radians(cy))), 1e-12)
        west, east = cx - max_km / 2 / km_lon, cx + max_km / 2 / km_lon
        south, north = cy - max_km / 2 / km_lat, cy + max_km / 2 / km_lat
        pad_km = 0
    width = max(east - west + 2 * pad_km / km_lon, min_km / km_lon)
    height = max(north - south + 2 * pad_km / km_lat, min_km / km_lat)
    west, east = _bounded_interval((west + east) / 2, width, 180)
    south, north = _bounded_interval((south + north) / 2, height, 90)
    return [west, south, east, north]


def _on_segment(point, a, b):
    x, y = point
    ax, ay = a[:2]
    bx, by = b[:2]
    cross = (x - ax) * (by - ay) - (y - ay) * (bx - ax)
    return (abs(cross) <= 1e-10 and min(ax, bx) - 1e-10 <= x <= max(ax, bx) + 1e-10
            and min(ay, by) - 1e-10 <= y <= max(ay, by) + 1e-10)


def _in_ring(point, ring):
    """Ray casting, returning 0 outside, 1 inside, 2 on the boundary."""
    if len(ring) < 3:
        return 0
    x, y = point
    inside = False
    for a, b in zip(ring, ring[1:] + ring[:1]):
        if _on_segment(point, a, b):
            return 2
        ax, ay = a[:2]
        bx, by = b[:2]
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            inside = not inside
    return int(inside)


def _in_polygon(point, rings):
    # Outer and hole boundaries belong to the polygon, but hole interiors do not.
    return bool(rings and _in_ring(point, rings[0]) and
                not any(_in_ring(point, hole) == 1 for hole in rings[1:]))


def _ring_area(ring):
    # Spherical area (unit sphere), so extracts at different latitudes compare
    # by surface area rather than raw square degrees.
    return abs(sum(
        math.radians(b[0] - a[0]) *
        (2 + math.sin(math.radians(a[1])) + math.sin(math.radians(b[1])))
        for a, b in zip(ring, ring[1:] + ring[:1])
    )) / 2


def pick_extract(bbox, index, min_coverage=0.8):
    """Smallest extract that contains the bbox centre and most of the bbox.

    Coverage is sampled on a 7x7 grid. Requiring every corner was too strict near
    borders and coasts (Buenos Aires' padded bbox reaches Uruguay → "south-america"),
    so an extract qualifies with >= min_coverage of the samples; if none does, the
    smallest extract containing the centre wins.
    """
    west, south, east, north = _bbox(bbox)
    n = 7
    grid = [(west + (east - west) * i / (n - 1), south + (north - south) * j / (n - 1))
            for i in range(n) for j in range(n)]
    centre = ((west + east) / 2, (south + north) / 2)
    candidates, fallback = [], []
    for feature in index.get("features", []):
        geometry = feature.get("geometry") or {}
        if geometry.get("type") == "Polygon":
            polygons = [geometry.get("coordinates", [])]
        elif geometry.get("type") == "MultiPolygon":
            polygons = geometry.get("coordinates", [])
        else:
            continue
        properties = feature.get("properties") or {}
        pbf = (properties.get("urls") or {}).get("pbf")
        if not pbf or not properties.get("id"):
            continue
        inside = lambda pt: any(_in_polygon(pt, rings) for rings in polygons)  # noqa: E731
        if not inside(centre):
            continue
        area = sum(_ring_area(rings[0]) - sum(map(_ring_area, rings[1:]))
                   for rings in polygons if rings)
        item = (area, properties["id"], {
            "id": properties["id"], "name": properties.get("name", properties["id"]),
            "pbf_url": pbf, "parent": properties.get("parent"),
        })
        fallback.append(item)
        if sum(map(inside, grid)) / len(grid) >= min_coverage:
            candidates.append(item)
    pool = candidates or fallback
    return min(pool, key=lambda item: (item[0], item[1]))[2] if pool else None


def load_index(cache_path):
    """Reuse a valid Geofabrik JSON cache for 30 days, otherwise refresh it.

    Corrupt caches are refetched. A failed refresh propagates the network error
    and leaves the old cache untouched rather than silently using stale data.
    """
    path = Path(cache_path)
    try:
        if 0 <= time.time() - path.stat().st_mtime < 30 * 86400:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("type") == "FeatureCollection" and isinstance(data.get("features"), list):
                return data
    except (OSError, ValueError, AttributeError):
        pass
    data = get_json(INDEX_URL)
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection" or not isinstance(data.get("features"), list):
        raise ValueError("Geofabrik index is not a GeoJSON FeatureCollection")
    path.parent.mkdir(parents=True, exist_ok=True)
    # NamedTemporaryFile avoids collisions between simultaneous setup sessions.
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=path.name + ".", delete=False) as output:
        temporary = Path(output.name)
        try:
            json.dump(data, output, ensure_ascii=False)
            output.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    return data


# ISO 3166-1 countries and territories (plus XK). Only ISO 639-1 languages
# belong here: e.g. Tok Pisin and Papiamento have no two-letter code. The first
# code is a practical default, not a claim that it is the only official language.
_COUNTRY_LANGUAGES = {
    "AD": "ca", "AE": "ar en", "AF": "ps fa", "AG": "en", "AI": "en",
    "AL": "sq", "AM": "hy", "AO": "pt", "AQ": "en", "AR": "es",
    "AS": "sm en", "AT": "de", "AU": "en", "AW": "nl es en", "AX": "sv",
    "AZ": "az", "BA": "bs hr sr", "BB": "en", "BD": "bn", "BE": "nl fr de",
    "BF": "fr", "BG": "bg", "BH": "ar en", "BI": "rn fr en", "BJ": "fr",
    "BL": "fr", "BM": "en", "BN": "ms en", "BO": "es qu ay", "BQ": "nl en es",
    "BR": "pt", "BS": "en", "BT": "dz", "BV": "no", "BW": "en tn",
    "BY": "be ru", "BZ": "en es", "CA": "en fr", "CC": "en ms", "CD": "fr ln sw kg lu",
    "CF": "fr sg", "CG": "fr ln kg", "CH": "de fr it rm", "CI": "fr", "CK": "en",
    "CL": "es", "CM": "fr en", "CN": "zh", "CO": "es", "CR": "es",
    "CU": "es", "CV": "pt", "CW": "nl en es", "CX": "en zh ms", "CY": "el tr",
    "CZ": "cs", "DE": "de", "DJ": "fr ar so aa", "DK": "da", "DM": "en",
    "DO": "es", "DZ": "ar fr", "EC": "es qu", "EE": "et ru", "EG": "ar",
    "EH": "ar es", "ER": "ti ar en", "ES": "es ca gl eu", "ET": "am om ti so",
    "FI": "fi sv", "FJ": "en fj hi", "FK": "en", "FM": "en", "FO": "fo da",
    "FR": "fr", "GA": "fr", "GB": "en cy gd", "GD": "en", "GE": "ka",
    "GF": "fr", "GG": "en fr", "GH": "en ak ee", "GI": "en", "GL": "kl da",
    "GM": "en", "GN": "fr ff", "GP": "fr", "GQ": "es fr pt", "GR": "el",
    "GS": "en", "GT": "es", "GU": "en ch", "GW": "pt", "GY": "en",
    "HK": "zh en", "HM": "en", "HN": "es", "HR": "hr", "HT": "ht fr",
    "HU": "hu", "ID": "id jv su", "IE": "en ga", "IL": "he ar", "IM": "en gv",
    "IN": "hi en bn te mr ta ur gu kn ml or pa as", "IO": "en", "IQ": "ar ku", "IR": "fa az ku",
    "IS": "is", "IT": "it", "JE": "en fr", "JM": "en", "JO": "ar",
    "JP": "ja", "KE": "sw en", "KG": "ky ru", "KH": "km", "KI": "en",
    "KM": "ar fr", "KN": "en", "KP": "ko", "KR": "ko", "KW": "ar en",
    "KY": "en", "KZ": "kk ru", "LA": "lo", "LB": "ar fr", "LC": "en",
    "LI": "de", "LK": "si ta", "LR": "en", "LS": "st en", "LT": "lt",
    "LU": "lb fr de", "LV": "lv ru", "LY": "ar", "MA": "ar fr", "MC": "fr",
    "MD": "ro ru", "ME": "sr bs sq hr", "MF": "fr", "MG": "mg fr", "MH": "mh en",
    "MK": "mk sq", "ML": "bm fr", "MM": "my", "MN": "mn", "MO": "zh pt",
    "MP": "en ch", "MQ": "fr", "MR": "ar fr", "MS": "en", "MT": "mt en",
    "MU": "en fr", "MV": "dv", "MW": "ny en", "MX": "es", "MY": "ms en zh ta",
    "MZ": "pt", "NA": "en af de", "NC": "fr", "NE": "ha fr", "NF": "en",
    "NG": "en ha yo ig", "NI": "es", "NL": "nl fy", "NO": "no nb nn se", "NP": "ne",
    "NR": "na en", "NU": "en", "NZ": "en mi", "OM": "ar", "PA": "es",
    "PE": "es qu ay", "PF": "fr ty", "PG": "en ho", "PH": "tl en", "PK": "ur en pa ps sd",
    "PL": "pl", "PM": "fr", "PN": "en", "PR": "es en", "PS": "ar",
    "PT": "pt", "PW": "en", "PY": "es gn", "QA": "ar en", "RE": "fr",
    "RO": "ro", "RS": "sr", "RU": "ru", "RW": "rw en fr sw", "SA": "ar",
    "SB": "en", "SC": "fr en", "SD": "ar en", "SE": "sv", "SG": "en zh ms ta",
    "SH": "en", "SI": "sl", "SJ": "no", "SK": "sk", "SL": "en", "SM": "it",
    "SN": "fr wo", "SO": "so ar", "SR": "nl", "SS": "en ar", "ST": "pt",
    "SV": "es", "SX": "en nl", "SY": "ar ku", "SZ": "ss en", "TC": "en",
    "TD": "ar fr", "TF": "fr", "TG": "fr ee", "TH": "th", "TJ": "tg ru",
    "TK": "en", "TL": "pt", "TM": "tk ru", "TN": "ar fr", "TO": "to en",
    "TR": "tr ku", "TT": "en", "TV": "en", "TW": "zh", "TZ": "sw en",
    "UA": "uk ru", "UG": "en sw lg", "UM": "en", "US": "en es", "UY": "es",
    "UZ": "uz ru", "VA": "it la", "VC": "en", "VE": "es", "VG": "en",
    "VI": "en", "VN": "vi", "VU": "bi en fr", "WF": "fr", "WS": "sm en",
    "XK": "sq sr", "YE": "ar", "YT": "fr", "ZA": "en zu xh af st tn ts ss ve nr",
    "ZM": "en ny", "ZW": "en sn nd",
}


def languages_for(country_code):
    """Ordered ISO 639-1 defaults; unknown countries have no known languages."""
    return _COUNTRY_LANGUAGES.get((country_code or "").upper(), "").split()


_LANGUAGE_ALIASES = {"iw": "he", "in": "id", "ji": "yi"}


def pick_language(accept_language_header_or_list, country_code):
    """Pick the highest-weight browser language supported by the country.

    Lists contain browser language tags in preference order. HTTP q=0 entries
    and wildcards are ignored; regional tags reduce to the primary language.
    """
    languages = languages_for(country_code)
    header = accept_language_header_or_list or []
    values = header.split(",") if isinstance(header, str) else header
    preferences = []
    for position, value in enumerate(values):
        if not isinstance(value, str):
            continue
        parts = value.strip().split(";")
        code = parts[0].strip().lower().replace("_", "-").split("-")[0]
        weight = 1.0
        for parameter in parts[1:]:
            if parameter.strip().lower().startswith("q="):
                try:
                    weight = float(parameter.strip()[2:])
                except ValueError:
                    weight = 0
        if 0 < weight <= 1:
            preferences.append((-weight, position, _LANGUAGE_ALIASES.get(code, code)))
    for _, _, code in sorted(preferences):
        if code in languages:
            return code
    return languages[0] if languages else "en"


# ISO 639-3 uses terminological codes (deu/fra/zho), not bibliographic aliases.
# Includes the common languages and every language used in the country table.
_ISO639_3 = dict(pair.split(":") for pair in """
aa:aar ab:abk ae:ave af:afr ak:aka am:amh an:arg ar:ara as:asm av:ava ay:aym az:aze
ba:bak be:bel bg:bul bi:bis bm:bam bn:ben bo:bod br:bre bs:bos ca:cat ce:che
ch:cha co:cos cr:cre cs:ces cu:chu cv:chv cy:cym da:dan de:deu dv:div dz:dzo ee:ewe
el:ell en:eng eo:epo es:spa et:est eu:eus fa:fas ff:ful fi:fin fj:fij fo:fao fr:fra
fy:fry ga:gle gd:gla gl:glg gn:grn gu:guj gv:glv ha:hau he:heb hi:hin ho:hmo hr:hrv
ht:hat hu:hun hy:hye hz:her ia:ina id:ind ie:ile ig:ibo ii:iii ik:ipk io:ido is:isl
it:ita iu:iku ja:jpn jv:jav ka:kat kg:kon ki:kik kj:kua kk:kaz kl:kal km:khm kn:kan
ko:kor kr:kau ks:kas ku:kur kv:kom kw:cor ky:kir la:lat lb:ltz lg:lug li:lim ln:lin
lo:lao lt:lit lu:lub lv:lav mg:mlg mh:mah mi:mri mk:mkd ml:mal mn:mon mr:mar ms:msa
mt:mlt my:mya na:nau nb:nob nd:nde ne:nep ng:ndo nl:nld nn:nno no:nor nr:nbl nv:nav
ny:nya oc:oci oj:oji om:orm or:ori os:oss pa:pan pi:pli pl:pol ps:pus pt:por qu:que
rm:roh rn:run ro:ron ru:rus rw:kin sa:san sc:srd sd:snd se:sme sg:sag si:sin sk:slk
sl:slv sm:smo sn:sna so:som sq:sqi sr:srp ss:ssw st:sot su:sun sv:swe sw:swa ta:tam
te:tel tg:tgk th:tha ti:tir tk:tuk tl:tgl tn:tsn to:ton tr:tur ts:tso tt:tat tw:twi
ty:tah ug:uig uk:ukr ur:urd uz:uzb ve:ven vi:vie vo:vol wa:wln wo:wol xh:xho yi:yid
yo:yor za:zha zh:zho zu:zul
""".split())


def to_iso639_3(code2):
    """Map an ISO 639-1 code (or regional tag) to ISO 639-3; unknown -> None."""
    code = (code2 or "").lower().replace("_", "-").split("-")[0]
    return _ISO639_3.get(_LANGUAGE_ALIASES.get(code, code))
