"""The paper kit: one PDF with what matters when there's no power. Uses the bundled reportlab.

Pages: emergency numbers and the nearest services to home · emergency contacts (from the vault, if it's
unlocked: contacts with a Relation filled in) · the family plan to fill in by hand · quick guides ·
checklists · upkeep tips. Content comes from app/data/guides.json, the same file the Tips page shows.
"""
from __future__ import annotations

import io
import json
import math
import time
import unicodedata
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)
from reportlab.platypus.flowables import CondPageBreak

from . import emergency

GUIDES = Path(__file__).resolve().parent.parent / "data" / "guides.json"
PARTS = ("numbers", "services", "contacts", "plan", "guides", "lists", "tips")
CATEGORIES = {   # same as CATEGORIES in ui/app.js
    "hospital": {"en": "Hospitals", "pt": "Hospitais", "es": "Hospitales"},
    "urgent": {"en": "Urgent care", "pt": "Urgência", "es": "Urgencias"},
    "ubs": {"en": "Clinics and health posts", "pt": "Clínicas e postos de saúde", "es": "Clínicas y centros de salud"},
    "pharmacy": {"en": "Pharmacies", "pt": "Farmácias", "es": "Farmacias"},
    "police": {"en": "Police", "pt": "Polícia", "es": "Policía"},
    "fire": {"en": "Fire stations", "pt": "Bombeiros", "es": "Bomberos"},
    "civil": {"en": "Civil protection", "pt": "Defesa Civil", "es": "Protección Civil"},
    "shelter": {"en": "Shelters and assembly points", "pt": "Abrigos e pontos de encontro", "es": "Refugios y puntos de encuentro"},
    "water": {"en": "Drinking water", "pt": "Água potável", "es": "Agua potable"},
}
NEAREST = {"hospital": 6, "urgent": 4, "pharmacy": 5, "ubs": 3, "police": 3, "fire": 3, "civil": 2, "shelter": 4, "water": 3}
W = {
    "title": {"en": "Survival kit on paper", "pt": "Kit de sobrevivência em papel", "es": "Kit de supervivencia en papel"},
    "made": {"en": "Printed {date}. Print it again after each update. Keep one copy at home and one in the go-bag.",
             "pt": "Impresso em {date}. Imprima de novo após cada atualização. Guarde uma cópia em casa e outra na mochila de emergência.",
             "es": "Impreso el {date}. Imprímalo de nuevo después de cada actualización. Guarde una copia en casa y otra en la mochila de emergencia."},
    "numbers": {"en": "Emergency numbers", "pt": "Números de emergência", "es": "Números de emergencia"},
    "services": {"en": "Nearest to home", "pt": "Mais perto de casa", "es": "Más cerca de casa"},
    "home": {"en": "Home", "pt": "Casa", "es": "Casa"},
    "nohome": {"en": "Set your home on the app's Home page to list the nearest hospitals, pharmacies and shelters here.",
               "pt": "Defina sua casa na página Início do app para listar aqui os hospitais, farmácias e abrigos mais próximos.",
               "es": "Defina su casa en la página Inicio de la app para listar aquí los hospitales, farmacias y refugios más cercanos."},
    "contacts": {"en": "Emergency contacts", "pt": "Contatos de emergência", "es": "Contactos de emergencia"},
    "nocontacts": {"en": "Write your most important numbers here (the vault was locked, or no contact has a Relation filled in).",
                   "pt": "Escreva aqui seus números mais importantes (o cofre estava bloqueado ou nenhum contato tem Relação preenchida).",
                   "es": "Escriba aquí sus números más importantes (la bóveda estaba bloqueada o ningún contacto tiene Relación)."},
    "name": {"en": "Name", "pt": "Nome", "es": "Nombre"}, "phone": {"en": "Phone", "pt": "Telefone", "es": "Teléfono"},
    "relation": {"en": "Relation", "pt": "Relação", "es": "Relación"}, "note": {"en": "Note", "pt": "Observação", "es": "Nota"},
    "address": {"en": "Address", "pt": "Endereço", "es": "Dirección"}, "km": {"en": "km", "pt": "km", "es": "km"},
    "plan": {"en": "Our family emergency plan", "pt": "Nosso plano de emergência da família", "es": "Nuestro plan de emergencia familiar"},
    "planintro": {"en": "Fill this in by hand, together. Everyone should know it.", "pt": "Preencham à mão, juntos. Todos devem conhecer o plano.",
                  "es": "Llénenlo a mano, juntos. Todos deben conocerlo."},
    "guides": {"en": "In an emergency", "pt": "Em uma emergência", "es": "En una emergencia"},
    "lists": {"en": "Prepare: checklists", "pt": "Prepare-se: listas", "es": "Prepárese: listas"},
    "tips": {"en": "Keep it working", "pt": "Mantenha funcionando", "es": "Manténgalo funcionando"},
    "disclaimer": {"en": "General guidance, not a replacement for training or professional help. Call the emergency number first.",
                   "pt": "Orientação geral, não substitui treinamento ou ajuda profissional. Ligue primeiro para o número de emergência.",
                   "es": "Orientación general, no reemplaza la capacitación ni la ayuda profesional. Llame primero al número de emergencia."},
}
PLAN_FIELDS = {
    "en": ["Meeting point near home", "Meeting point outside the neighborhood", "Out-of-area contact (name and phone)",
           "Who picks up the children / elderly", "School and work emergency plans", "Water, power and gas shut-offs are at",
           "Pets: who takes them and where", "Medicines each person needs", "Where the go-bags and this drive are kept",
           "Local radio station for emergency information"],
    "pt": ["Ponto de encontro perto de casa", "Ponto de encontro fora do bairro", "Contato fora da cidade (nome e telefone)",
           "Quem busca as crianças / idosos", "Planos de emergência da escola e do trabalho", "Registros de água, luz e gás ficam em",
           "Animais: quem leva e para onde", "Remédios de que cada pessoa precisa", "Onde ficam as mochilas e este pendrive",
           "Rádio local com informações de emergência"],
    "es": ["Punto de encuentro cerca de casa", "Punto de encuentro fuera del barrio", "Contacto fuera de la ciudad (nombre y teléfono)",
           "Quién recoge a los niños / mayores", "Planes de emergencia de la escuela y del trabajo", "Las llaves de agua, luz y gas están en",
           "Mascotas: quién las lleva y adónde", "Medicinas que necesita cada persona", "Dónde están las mochilas y esta unidad",
           "Radio local con información de emergencia"],
}
SWAP = {"→": "->", "←": "<-", "≈": "~", "≥": ">=", "≤": "<=", "✓": "v", "☐": "[ ]", "•": "-", "−": "-", " ": " ", " ": " "}


def _safe(text) -> str:
    """Standard PDF fonts cover Windows-1252 only: swap or drop anything else (emoji, arrows) so nothing prints as ■."""
    text = "".join(SWAP.get(ch, ch) for ch in str(text or ""))
    out = []
    for ch in text:
        try:
            ch.encode("cp1252")
            out.append(ch)
        except UnicodeEncodeError:
            base = unicodedata.normalize("NFKD", ch).encode("cp1252", "ignore").decode("cp1252")
            out.append(base)
    return "".join(out).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _l(value, lang):
    return value.get(lang) or value.get("en") or "" if isinstance(value, dict) else str(value or "")


def _km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def nearest(services_json: Path, home: tuple[float, float]) -> dict[str, list[dict]]:
    """The closest places per category to home (services.json rows → dicts)."""
    data = json.loads(services_json.read_text(encoding="utf-8"))
    fields = data["fields"]["services"]
    rows = [dict(zip(fields, r)) for r in data["services"]]
    out = {}
    for cat, n in NEAREST.items():
        found = sorted((r for r in rows if r.get("cat") == cat and r.get("lat") is not None),
                       key=lambda r: _km(home, (r["lat"], r["lon"])))[:n]
        if found:
            out[cat] = [{**r, "km": _km(home, (r["lat"], r["lon"]))} for r in found]
    return out


def build(out, *, lang="en", paper="A4", parts=PARTS, country="", place="", home=None, services_json=None,
          contacts=None, guides_path=GUIDES) -> None:
    """Write the paper kit PDF to `out` (a path or a binary file object)."""
    lang = lang if lang in ("en", "pt", "es") else "en"
    w = lambda key: _safe(_l(W[key], lang))
    guides = json.loads(Path(guides_path).read_text(encoding="utf-8"))
    size = letter if str(paper).lower() == "letter" else A4
    doc = SimpleDocTemplate(out, pagesize=size, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
                            title=_l(W["title"], lang), author="Survival Drive")
    width = size[0] - 28 * mm
    base = ParagraphStyle("base", fontName="Helvetica", fontSize=9, leading=11.5, alignment=TA_LEFT)
    small = ParagraphStyle("small", parent=base, fontSize=7.5, leading=9.5, textColor=colors.HexColor("#444444"))
    h1 = ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=17, leading=21, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=12.5, leading=15, spaceBefore=8, spaceAfter=4,
                        textColor=colors.HexColor("#176b5b"))
    h3 = ParagraphStyle("h3", parent=base, fontName="Helvetica-Bold", fontSize=10, leading=12.5, spaceBefore=6, spaceAfter=2)
    big = ParagraphStyle("big", parent=base, fontName="Helvetica-Bold", fontSize=15, leading=18, textColor=colors.HexColor("#b52235"))
    warn = ParagraphStyle("warn", parent=base, fontName="Helvetica-Oblique", fontSize=8.5, leading=10.5, textColor=colors.HexColor("#8a1c2b"))
    grid = TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#999999")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                       ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                       ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee"))])
    story = [Paragraph(w("title") + (f" – {_safe(place)}" if place else ""), h1),
             Paragraph(_safe(_l(W["made"], lang).format(date=time.strftime("%Y-%m-%d"))), small), Spacer(1, 4)]
    sections = guides["sections"]

    if "numbers" in parts:
        story.append(Paragraph(w("numbers"), h2))
        rows = emergency.flat_list(country, lang) if country else []
        cells = [[Paragraph(_safe(r["number"]), big), Paragraph(f"<b>{_safe(r['label'])}</b>" + (f"<br/>{_safe(r['note'])}" if r.get("note") else ""), base)]
                 for r in rows]
        if cells:
            pairs = [cells[i] + (cells[i + 1] if i + 1 < len(cells) else ["", ""]) for i in range(0, len(cells), 2)]
            t = Table(pairs, colWidths=[22 * mm, width / 2 - 22 * mm, 22 * mm, width / 2 - 22 * mm])
            t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#cccccc"))]))
            story.append(t)

    if "services" in parts:
        story.append(Paragraph(w("services"), h2))
        if home and services_json and Path(services_json).is_file():
            label = home.get("label") or f"{home['lat']:.5f}, {home['lon']:.5f}"
            story.append(Paragraph(f"<b>{w('home')}:</b> {_safe(label)} ({home['lat']:.5f}, {home['lon']:.5f})", small))
            for cat, places in nearest(Path(services_json), (home["lat"], home["lon"])).items():
                rows = [[Paragraph(f"<b>{w('name')}</b>", small), Paragraph(f"<b>{w('address')}</b>", small),
                         Paragraph(f"<b>{w('phone')}</b>", small), Paragraph(f"<b>{w('km')}</b>", small)]]
                for p in places:
                    addr = ", ".join(x for x in (p.get("address"), p.get("bairro"), p.get("city")) if x)
                    flags = " (24h)" if "24h" in (p.get("flags") or []) else ""
                    rows.append([Paragraph(_safe(p.get("name") or "—") + flags, base), Paragraph(_safe(addr), small),
                                 Paragraph(_safe(p.get("phone") or ""), small), Paragraph(f"{p['km']:.1f}", small)])
                t = Table(rows, colWidths=[width * 0.36, width * 0.40, width * 0.15, width * 0.09], repeatRows=1)
                t.setStyle(grid)
                story.append(KeepTogether([Paragraph(_safe(_l(CATEGORIES[cat], lang)), h3), t]))
        else:
            story.append(Paragraph(w("nohome"), base))

    if "contacts" in parts:
        story += [CondPageBreak(60 * mm), Paragraph(w("contacts"), h2)]
        rows = [[Paragraph(f"<b>{w(k)}</b>", small) for k in ("name", "relation", "phone", "note")]]
        for c in contacts or []:
            rows.append([Paragraph(_safe(c.get(k, "")), base if k == "name" else small) for k in ("name", "relation", "phone", "note")])
        if len(rows) == 1:
            story.append(Paragraph(w("nocontacts"), small))
        filled = len(rows)
        rows += [["", "", "", ""] for _ in range(max(4, 12 - filled))]   # room to write more by hand
        t = Table(rows, colWidths=[width * 0.3, width * 0.2, width * 0.22, width * 0.28],
                  rowHeights=[None] * filled + [8 * mm] * (len(rows) - filled), repeatRows=1)
        t.setStyle(grid)
        story.append(t)

    if "plan" in parts:
        story += [PageBreak(), Paragraph(w("plan"), h2), Paragraph(w("planintro"), small), Spacer(1, 4)]
        rows = [[Paragraph(f"<b>{_safe(f)}</b>", small), ""] for f in PLAN_FIELDS[lang]]
        t = Table(rows, colWidths=[width * 0.34, width * 0.66], rowHeights=[16 * mm] * len(rows))
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#999999")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        story.append(t)

    def section_blocks(kind):
        for s in (x for x in sections if x["kind"] == kind):
            block = [Paragraph(_safe(_l(s["title"], lang)), h3), Paragraph(_safe(_l(s.get("intro"), lang)), small)]
            if kind == "list":
                def box():  # a small square to tick, not a cell as tall as the item
                    sq = Table([[""]], colWidths=[3.2 * mm], rowHeights=[3.2 * mm])
                    sq.setStyle(TableStyle([("BOX", (0, 0), (0, 0), 0.7, colors.black)]))
                    return sq
                rows = [[box(), Paragraph(_safe(_l(i["text"], lang)) + (f" <font size=7 color='#555555'>({_safe(_l(i['note'], lang))})</font>" if i.get("note") else ""), base)]
                        for i in s["items"]]
                t = Table(rows, colWidths=[5 * mm, width - 5 * mm])
                t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (1, 0), (1, -1), 5),
                                       ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
                                       ("LEFTPADDING", (0, 0), (0, -1), 0), ("TOPPADDING", (0, 0), (0, -1), 2.5)]))
                block.append(t)
            else:
                for n, i in enumerate(s["items"], 1):
                    lead = f"<b>{n}.</b> " if kind == "guide" else "- "
                    note = f" <font size=7 color='#555555'>{_safe(_l(i['note'], lang))}</font>" if i.get("note") else ""
                    block.append(Paragraph(lead + _safe(_l(i["text"], lang)) + note, base))
            if s.get("warning"):
                block.append(Paragraph(_safe(_l(s["warning"], lang)), warn))
            yield KeepTogether(block)

    for part, kind in (("guides", "guide"), ("lists", "list"), ("tips", "tip")):
        if part in parts:
            story += [PageBreak(), Paragraph(w(part), h2)]
            if kind == "guide":
                story.append(Paragraph(w("disclaimer"), warn))
            story += list(section_blocks(kind))

    def footer(canvas, doc_):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#777777"))
        canvas.drawString(14 * mm, 8 * mm, _l(W["title"], lang).encode("cp1252", "replace").decode("cp1252"))
        canvas.drawRightString(size[0] - 14 * mm, 8 * mm, str(doc_.page))
        canvas.restoreState()
    doc.build(story, onFirstPage=footer, onLaterPages=footer)


def build_bytes(**kwargs) -> bytes:
    buf = io.BytesIO()
    build(buf, **kwargs)
    return buf.getvalue()
