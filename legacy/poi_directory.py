#!/usr/bin/env python3
"""
Emergency services directory (PDF) from an OpenStreetMap .osm.pbf file.

Lists hospitals, UPA/AMA/pronto-socorro, UBS, pharmacies (24h flagged), fire stations,
police, Defesa Civil, shelters and drinking water, with address, nearest bairro, phone,
grid reference on the A0 city map (and the A1 Centro map) and coordinates you can paste
into the offline route planner.

    python poi_directory.py sao-paulo-region.osm.pbf servicos-emergencia.pdf

Requires: pip install osmium matplotlib numpy reportlab   (render_map.py must be in the same folder)
Map data © OpenStreetMap contributors, ODbL.
"""
import argparse
import json
import datetime as dt
import os
import sys
from collections import Counter, defaultdict
from xml.sax.saxutils import escape

import numpy as np
import osmium
import osmium.filter
import matplotlib
from matplotlib.path import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render_map as rm  # noqa: E402  (shared grid + health classification)

from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4, landscape  # noqa: E402
from reportlab.lib.styles import ParagraphStyle  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.pdfbase import pdfmetrics  # noqa: E402
from reportlab.pdfbase.ttfonts import TTFont  # noqa: E402
from reportlab.platypus import (BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer,  # noqa: E402
                                Table, TableStyle, PageBreak, KeepTogether, CondPageBreak)

CITY = "São Paulo"
CATEGORIES = [  # key, heading, one-line description
    ("hospital", "Hospitais", "PS = tem pronto-socorro / emergência segundo o OpenStreetMap"),
    ("urgent", "UPA, AMA e pronto-atendimento", "Atendimento de urgência sem internação"),
    ("ubs", "UBS e postos de saúde", "Atenção básica, vacinas, curativos"),
    ("pharmacy", "Farmácias", "24h = horário 24/7 informado no OpenStreetMap"),
    ("fire", "Corpo de Bombeiros", "Emergência: 193"),
    ("police", "Polícia", "Delegacias, batalhões e bases. Emergência: 190"),
    ("civil", "Defesa Civil", "Emergência: 199"),
    ("shelter", "Abrigos e pontos de encontro", "Centros de acolhida e pontos de encontro mapeados"),
    ("water", "Água potável", "Bebedouros e fontes públicas mapeados"),
]
EMERGENCY_NUMBERS = [
    ("190", "Polícia Militar"),
    ("192", "SAMU (ambulância)"),
    ("193", "Corpo de Bombeiros"),
    ("199", "Defesa Civil"),
    ("188", "CVV – apoio emocional (24h)"),
]
PLACE_KINDS = ("neighbourhood", "quarter", "suburb", "borough", "city_district")


def category(t):
    hk = rm.health_kind(t)
    if hk:
        return hk
    am = t.get("amenity")
    if am == "pharmacy" or t.get("healthcare") == "pharmacy":
        return "pharmacy"
    if am == "fire_station":
        return "fire"
    if am == "police":
        return "police"
    if "defesa civil" in (t.get("name") or "").lower():
        return "civil"
    if t.get("social_facility") == "shelter" or t.get("emergency") == "assembly_point" or am == "shelter" and t.get("shelter_type") == "emergency":
        return "shelter"
    if am == "drinking_water":
        return "water"
    return None


def address(t):
    street = t.get("addr:street") or ""
    num = t.get("addr:housenumber") or ""
    a = f"{street}, {num}" if street and num else street
    pc = t.get("addr:postcode")
    if pc:
        a = f"{a} – CEP {pc}" if a else f"CEP {pc}"
    return a


def phone(t):
    p = t.get("phone") or t.get("contact:phone") or ""
    return p.split(";")[0].strip()


def collect(pbf, want_streets=False):
    pois, places, munis, streets, stations = [], [], [], [], []
    keys = ("amenity", "healthcare", "social_facility", "emergency", "office", "name", "place", "boundary") + \
        (("highway", "railway", "public_transport") if want_streets else ())
    fp = (osmium.FileProcessor(pbf)
          .with_locations(storage="flex_mem")
          .with_areas(osmium.filter.KeyFilter("amenity", "healthcare", "boundary", "social_facility", "office"))
          .with_filter(osmium.filter.KeyFilter(*keys)))
    n = 0
    for o in fp:
        n += 1
        if n % 500000 == 0:
            print(f"  … {n:,} objects", file=sys.stderr, flush=True)
        if o.is_way():
            if want_streets and o.tags.get("highway") and o.tags.get("name") and not o.is_closed():
                try:
                    pts = [(nd.lon, nd.lat) for nd in o.nodes]
                except osmium.InvalidLocationError:
                    continue
                if len(pts) >= 2:
                    a = np.array(pts)
                    ln = float(np.hypot(np.diff(a[:, 0]) * 102, np.diff(a[:, 1]) * 111).sum())
                    mid = pts[len(pts) // 2]
                    streets.append((o.tags.get("name"), mid[0], mid[1], ln))
            continue
        if o.is_relation():
            continue
        t = o.tags
        if o.is_area():
            if t.get("boundary") == "administrative" and t.get("admin_level") == "8" and t.get("name"):
                verts, codes = [], []
                for outer in o.outer_rings():
                    pts = [(nd.lon, nd.lat) for nd in outer]
                    if len(pts) >= 3:
                        verts += pts
                        codes += [Path.MOVETO] + [Path.LINETO] * (len(pts) - 2) + [Path.CLOSEPOLY]
                if verts:
                    munis.append((t.get("name"), Path(np.array(verts), codes)))
                continue
            cat = category(t)
            if not cat:
                continue
            c = rm.area_centroid(o)
            if c:
                pois.append(make_poi(c[0], c[1], t, cat))
        elif o.is_node():
            if not o.location.valid():
                continue
            if t.get("place") in PLACE_KINDS and t.get("name"):
                places.append((o.location.lon, o.location.lat, t.get("name"), t.get("place")))
            elif want_streets and t.get("name") and (t.get("railway") in ("station", "halt") or t.get("public_transport") == "station"):
                kind = "metro" if (t.get("station") == "subway" or t.get("subway") == "yes") else "station"
                stations.append((o.location.lon, o.location.lat, t.get("name"), kind))
            cat = category(t)
            if cat:
                pois.append(make_poi(o.location.lon, o.location.lat, t, cat))
    return pois, places, munis, streets, stations


def make_poi(lon, lat, t, cat):
    default = {"pharmacy": "Farmácia", "water": "Água potável", "fire": "Corpo de Bombeiros",
               "police": "Polícia", "shelter": "Abrigo"}.get(cat, "(sem nome)")
    oh = t.get("opening_hours") or ""
    flags = []
    if cat == "hospital" and t.get("emergency") == "yes":
        flags.append("PS")
    if "24/7" in oh or "24h" in (t.get("name") or "").lower():
        flags.append("24h")
    return dict(lon=lon, lat=lat, name=t.get("name") or default, named=bool(t.get("name")), cat=cat,
                addr=address(t), city_tag=t.get("addr:city") or "", suburb_tag=t.get("addr:suburb") or "",
                phone=phone(t), flags=flags)


def enrich(pois, places, munis, frames):
    # dedupe (same name nearby: node + building outline)
    by_cat = defaultdict(list)
    for p in pois:
        by_cat[p["cat"]].append(p)
    out = []
    for cat, items in by_cat.items():
        named = [p for p in items if p["named"]]
        kept = rm.dedupe([(p["lon"], p["lat"], p["name"], p) for p in named], km=0.3)
        out += [k[3] for k in kept] + [p for p in items if not p["named"]]
    pois = out
    if not pois:
        return pois
    pts = np.array([(p["lon"], p["lat"]) for p in pois])
    # municipality
    muni = np.array([""] * len(pois), dtype=object)
    for name, path in munis:
        inside = path.contains_points(pts)
        muni[inside & (muni == "")] = name
    # nearest bairro (prefer neighbourhood within 1.5 km, else any place within 3 km)
    if places:
        pl = np.array([(p[0], p[1]) for p in places])
        fine = np.array([p[3] in ("neighbourhood", "quarter") for p in places])
    for i, p in enumerate(pois):
        p["muni"] = muni[i] or p["city_tag"] or "—"
        b = p["suburb_tag"]
        if not b and places:
            d = np.hypot((pl[:, 0] - p["lon"]) * 102.0, (pl[:, 1] - p["lat"]) * 111.0)
            dm = np.where(fine, d, np.inf)
            j = int(dm.argmin())
            if dm[j] <= 1.5:
                b = places[j][2]
            else:
                j = int(d.argmin())
                if d[j] <= 3.0:
                    b = places[j][2]
        p["bairro"] = b
        p["refs"] = {label: rm.grid_ref(fr, p["lon"], p["lat"]) for label, fr in frames}
    return pois


def grid_sort_key(ref):
    if not ref:
        return (9999, 9999)
    letters = ref.rstrip("0123456789")
    col = 0
    for ch in letters:
        col = col * 26 + (ord(ch) - 64)
    return (col, int(ref[len(letters):]))


def register_fonts():
    base = os.path.join(matplotlib.get_data_path(), "fonts", "ttf")
    pdfmetrics.registerFont(TTFont("DejaVu", os.path.join(base, "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVu-Bold", os.path.join(base, "DejaVuSans-Bold.ttf")))
    from reportlab.pdfbase.pdfmetrics import registerFontFamily
    registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold", italic="DejaVu", boldItalic="DejaVu-Bold")


class Doc(BaseDocTemplate):
    def __init__(self, path, title, data_date):
        super().__init__(path, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                         topMargin=14 * mm, bottomMargin=12 * mm, title=title,
                         subject="Map data © OpenStreetMap contributors (ODbL)")
        self.data_date = data_date
        frame = Frame(self.leftMargin, self.bottomMargin, self.width, self.height, id="f")
        self.addPageTemplates([PageTemplate(id="p", frames=[frame], onPage=self._decorate)])

    def _decorate(self, canvas, doc):
        canvas.saveState()
        canvas.setFont("DejaVu", 7)
        canvas.setFillColor(colors.HexColor("#666666"))
        w, h = self.pagesize
        canvas.drawString(12 * mm, 7 * mm, f"Dados © colaboradores do OpenStreetMap (ODbL) · dados de {self.data_date} · "
                                           "emergência: 190 polícia · 192 SAMU · 193 bombeiros · 199 Defesa Civil")
        canvas.drawRightString(w - 12 * mm, 7 * mm, f"{doc.page}")
        canvas.restoreState()

    def afterFlowable(self, f):
        if isinstance(f, Paragraph) and getattr(f, "_bookmark", None):
            key, level = f._bookmark
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(f.getPlainText(), key, level=level, closed=level == 0)


def build_pdf(pois, out, title, data_date, frame_labels):
    register_fonts()
    st = {
        "title": ParagraphStyle("t", fontName="DejaVu-Bold", fontSize=24, leading=28, spaceAfter=4),
        "sub": ParagraphStyle("s", fontName="DejaVu", fontSize=10, leading=13, textColor=colors.HexColor("#444444")),
        "h1": ParagraphStyle("h1", fontName="DejaVu-Bold", fontSize=15, leading=19, spaceBefore=12, spaceAfter=2,
                             textColor=colors.HexColor("#c8102e")),
        "h2": ParagraphStyle("h2", fontName="DejaVu-Bold", fontSize=10.5, leading=13, spaceBefore=8, spaceAfter=3),
        "note": ParagraphStyle("n", fontName="DejaVu", fontSize=8, leading=10, textColor=colors.HexColor("#555555"), spaceAfter=4),
        "body": ParagraphStyle("b", fontName="DejaVu", fontSize=9.5, leading=13),
        "cell": ParagraphStyle("c", fontName="DejaVu", fontSize=7.2, leading=8.6),
        "cellb": ParagraphStyle("cb", fontName="DejaVu-Bold", fontSize=7.2, leading=8.6),
        "big": ParagraphStyle("big", fontName="DejaVu-Bold", fontSize=20, leading=24),
    }
    doc = Doc(out, title, data_date)
    story = []
    counter = [0]

    def heading(text, style, level):
        p = Paragraph(text, st[style])
        counter[0] += 1
        p._bookmark = (f"b{counter[0]}", level)
        return p

    # ---- cover
    story += [Paragraph(escape(title), st["title"]),
              Paragraph(f"Gerado em {dt.date.today():%d/%m/%Y} a partir de dados do OpenStreetMap de {data_date}. "
                        "Confirme por telefone quando puder: os dados são colaborativos e podem estar desatualizados.", st["sub"]),
              Spacer(1, 6 * mm)]
    nums = Table([[Paragraph(n, st["big"]), Paragraph(escape(d), st["body"])] for n, d in EMERGENCY_NUMBERS],
                 colWidths=[22 * mm, 80 * mm], hAlign="LEFT")
    nums.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, -2), 0.3, colors.lightgrey),
                              ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#c8102e"))]))
    counts = Counter(p["cat"] for p in pois)
    howto = [
        "<b>Mapa</b>: referência da grade do mapa A0 da cidade (colunas A, B, C… da esquerda para a direita; "
        "linhas 1, 2, 3… de cima para baixo). Entre parênteses, a referência no mapa A1 do Centro expandido.",
        "<b>Coordenadas</b>: copie e cole (ex.: <font face='DejaVu-Bold'>-23.5571,-46.6680</font>) na busca do planejador "
        "de rotas offline para traçar o caminho até o local.",
        "<b>Bairro</b>: bairro mapeado mais próximo (aproximado).",
        "Cada seção começa pela cidade de São Paulo, ordenada pela grade do mapa, e depois os demais municípios da região.",
        "Use Ctrl+F / Cmd+F para procurar por nome, rua ou bairro.",
    ]
    summary = Table([[Paragraph(f"<b>{escape(h)}</b>", st["body"]), Paragraph(f"{counts.get(k, 0):,}".replace(",", "."), st["body"])]
                     for k, h, _ in CATEGORIES], colWidths=[70 * mm, 20 * mm], hAlign="LEFT")
    summary.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -2), 0.3, colors.lightgrey)]))
    cover = Table([[[Paragraph("Números de emergência", st["h2"]), nums,
                     Paragraph("Alertas da Defesa Civil por SMS: envie seu CEP para 40199.", st["note"])],
                    [Paragraph("Como usar", st["h2"])] + [Paragraph("• " + h, st["body"]) for h in howto] +
                    [Paragraph("Conteúdo", st["h2"]), summary]]],
                  colWidths=[110 * mm, None])
    cover.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story += [cover, PageBreak()]

    # ---- sections
    hdr = ["Nome", "Endereço", "Bairro", "Telefone", "Mapa", "Coordenadas"]
    widths = [70 * mm, 72 * mm, 34 * mm, 30 * mm, 20 * mm, 47 * mm]
    first_label, second_label = frame_labels[0], (frame_labels[1] if len(frame_labels) > 1 else None)
    for key, heading_text, desc in CATEGORIES:
        items = [p for p in pois if p["cat"] == key]
        if not items:
            continue
        story.append(heading(f"{escape(heading_text)} ({len(items)})", "h1", 0))
        story.append(Paragraph(escape(desc), st["note"]))
        groups = defaultdict(list)
        for p in items:
            groups[p["muni"]].append(p)
        order = sorted(groups, key=lambda m: (m != CITY, m == "—", m))
        for muni in order:
            rows = groups[muni]
            if muni == CITY:
                rows.sort(key=lambda p: (grid_sort_key(p["refs"].get(first_label)), p["name"]))
            else:
                rows.sort(key=lambda p: (p["bairro"], p["name"]))
            label = muni if muni != "—" else "Município não identificado"
            story.append(heading(f"{escape(heading_text)} – {escape(label)} ({len(rows)})", "h2", 1))
            data = [[Paragraph(h, st["cellb"]) for h in hdr]]
            for p in rows:
                flags = "".join(f" <font color='#c8102e'><b>[{f}]</b></font>" for f in p["flags"])
                ref = p["refs"].get(first_label) or ""
                if second_label and p["refs"].get(second_label):
                    ref = f"{ref} ({p['refs'][second_label]})"
                data.append([Paragraph(escape(p["name"]) + flags, st["cell"]),
                             Paragraph(escape(p["addr"]), st["cell"]),
                             Paragraph(escape(p["bairro"]), st["cell"]),
                             Paragraph(escape(p["phone"]), st["cell"]),
                             Paragraph(f"<b>{escape(ref)}</b>", st["cell"]),
                             Paragraph(f"{p['lat']:.5f},{p['lon']:.5f}", st["cell"])])
            t = Table(data, colWidths=widths, repeatRows=1)
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7f7f7")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
                ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.grey),
            ]))
            story.append(KeepTogether([story.pop(), t]) if len(rows) <= 6 else t)
        story.append(CondPageBreak(70 * mm))
    doc.build(story)


def nearest_bairro(lons, lats, places):
    """Vectorised nearest-place lookup (neighbourhood within 1.5 km, else any place within 3 km)."""
    out = [""] * len(lons)
    if not places:
        return out
    pl = np.array([(p[0], p[1]) for p in places])
    fine = np.array([p[3] in ("neighbourhood", "quarter") for p in places])
    for s0 in range(0, len(lons), 2000):
        x = np.asarray(lons[s0:s0 + 2000])[:, None]
        y = np.asarray(lats[s0:s0 + 2000])[:, None]
        d = np.hypot((pl[None, :, 0] - x) * 102.0, (pl[None, :, 1] - y) * 111.0)
        dm = np.where(fine[None, :], d, np.inf)
        jf, ja = dm.argmin(1), d.argmin(1)
        for i in range(len(x)):
            if dm[i, jf[i]] <= 1.5:
                out[s0 + i] = places[jf[i]][2]
            elif d[i, ja[i]] <= 3.0:
                out[s0 + i] = places[ja[i]][2]
    return out


def write_json(path, pois, places, munis, streets, data_date, stations=()):
    """Compact data file for the offline assistant: services, bairros and street names with coordinates."""
    # streets: one entry per name per ~1.5 km (keeps the longest segment as the representative point)
    streets.sort(key=lambda s: -s[3])
    kept = rm.dedupe([(s[1], s[2], s[0]) for s in streets], km=1.5)
    sb = nearest_bairro([k[0] for k in kept], [k[1] for k in kept], places)
    if munis and kept:
        pts = np.array([(k[0], k[1]) for k in kept])
        smuni = np.array([""] * len(kept), dtype=object)
        for name, path_ in munis:
            inside = path_.contains_points(pts)
            smuni[inside & (smuni == "")] = name
    else:
        smuni = [""] * len(kept)
    r5 = lambda v: round(float(v), 5)  # noqa: E731
    data = {
        "data_date": data_date,
        "generated": dt.date.today().isoformat(),
        "categories": {k: h for k, h, _ in CATEGORIES},
        "fields": {"services": ["cat", "name", "lat", "lon", "address", "bairro", "phone", "flags", "grid_A0", "grid_A1", "city"],
                   "places": ["name", "lat", "lon", "kind"],
                   "streets": ["name", "lat", "lon", "bairro", "city"]},
        "services": [[p["cat"], p["name"], r5(p["lat"]), r5(p["lon"]), p["addr"], p["bairro"], p["phone"],
                      " ".join(p["flags"]), p["refs"].get("A0") or "", p["refs"].get("A1") or "", p["muni"]]
                     for p in pois],
        "places": [[p[2], r5(p[1]), r5(p[0]), p[3]] for p in places] +
                  [[s[2], r5(s[1]), r5(s[0]), s[3]] for s in rm.dedupe(list(stations), km=0.5)],
        "streets": [[k[2], r5(k[1]), r5(k[0]), sb[i], str(smuni[i])] for i, k in enumerate(kept)],
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print(f"  wrote {path}: {len(data['services'])} services, {len(data['places'])} places, "
          f"{len(data['streets'])} streets", file=sys.stderr)


def data_date_of(pbf):
    try:
        h = osmium.io.Reader(pbf, osmium.osm.osm_entity_bits.NOTHING).header()
        ts = h.get("osmosis_replication_timestamp")
        if ts:
            return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).strftime("%d/%m/%Y")
    except Exception:
        pass
    return dt.datetime.fromtimestamp(os.path.getmtime(pbf)).strftime("%d/%m/%Y")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pbf")
    ap.add_argument("pdf")
    ap.add_argument("--map-bbox", default=",".join(map(str, rm.DEFAULT_BBOX)), help="bbox of the A0 city map (for grid refs)")
    ap.add_argument("--map-paper", default="A0")
    ap.add_argument("--centro-bbox", default="-46.735,-23.635,-46.565,-23.495", help="bbox of the Centro map ('' to omit)")
    ap.add_argument("--centro-paper", default="A1")
    ap.add_argument("--title", default="São Paulo – Serviços de emergência")
    ap.add_argument("--json", help="also write a data file (services, bairros, streets) for the offline assistant")
    a = ap.parse_args()

    frames = [("A0", rm.map_frame(tuple(float(v) for v in a.map_bbox.split(",")), a.map_paper))]
    if a.centro_bbox:
        frames.append(("A1", rm.map_frame(tuple(float(v) for v in a.centro_bbox.split(",")), a.centro_paper)))
    print(f"Reading {a.pbf} …", file=sys.stderr)
    pois, places, munis, streets, stations = collect(a.pbf, want_streets=bool(a.json))
    pois = enrich(pois, places, munis, frames)
    c = Counter(p["cat"] for p in pois)
    print("  " + ", ".join(f"{k}: {c.get(k, 0)}" for k, _, _ in CATEGORIES) + f"  (municipalities: {len(munis)})", file=sys.stderr)
    build_pdf(pois, a.pdf, a.title, data_date_of(a.pbf), [f[0] for f in frames])
    if a.json:
        write_json(a.json, pois, places, munis, streets, data_date_of(a.pbf), stations)
    print(f"Done → {a.pdf}", file=sys.stderr)


if __name__ == "__main__":
    main()
