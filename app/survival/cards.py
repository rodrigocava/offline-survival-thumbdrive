"""Local ID-1 emergency cards. Print portrait, duplex, flip on long edge.

Each sheet is emitted as a front/back page pair. The back *positions* are
reflected across the sheet's vertical centre; the text stays readable.
"""

import argparse
import json
import math
from pathlib import Path
import unicodedata

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from . import emergency


CARD_WIDTH, CARD_HEIGHT = 85.6 * mm, 54 * mm
MARGIN, GAP = 9 * mm, 2 * mm  # Crop marks extend 0.9 mm past the card.
PRINT_INSTRUCTIONS = "print double-sided, flip on long edge, 100% scale"
_KEYS = ("title", "birth_date", "blood_type", "allergies", "medications",
         "conditions", "address", "notes", "contacts", "verify", "empty")
_WORDS = {
    "en": ("EMERGENCY", "Born", "Blood type", "Allergies", "Medications", "Conditions", "Address", "Notes", "Emergency contacts", "VERIFY LOCAL NUMBERS - 112 may not connect", "Not provided"),
    "pt": ("EMERGÊNCIA", "Nascimento", "Tipo sanguíneo", "Alergias", "Medicamentos", "Condições", "Endereço", "Notas", "Contatos de emergência", "CONFIRME OS NÚMEROS LOCAIS - 112 pode não funcionar", "Não informado"),
    "es": ("EMERGENCIA", "Nacimiento", "Grupo sanguíneo", "Alergias", "Medicamentos", "Condiciones", "Dirección", "Notas", "Contactos de emergencia", "VERIFIQUE LOS NÚMEROS LOCALES - 112 puede no funcionar", "Sin información"),
    "fr": ("URGENCE", "Naissance", "Groupe sanguin", "Allergies", "Médicaments", "Pathologies", "Adresse", "Notes", "Contacts d'urgence", "VÉRIFIER LES NUMÉROS LOCAUX - 112 peut échouer", "Non renseigné"),
    "de": ("NOTFALL", "Geburtsdatum", "Blutgruppe", "Allergien", "Medikamente", "Erkrankungen", "Adresse", "Notizen", "Notfallkontakte", "LOKALE NUMMERN PRÜFEN - 112 eventuell unerreichbar", "Keine Angabe"),
    "it": ("EMERGENZA", "Nascita", "Gruppo sanguigno", "Allergie", "Farmaci", "Patologie", "Indirizzo", "Note", "Contatti di emergenza", "VERIFICARE I NUMERI LOCALI - 112 potrebbe non funzionare", "Non indicato"),
}


def _words(lang):
    language = str(lang or "en").lower().replace("_", "-").split("-")[0]
    return dict(zip(_KEYS, _WORDS.get(language, _WORDS["en"])))


def _text(value):
    if isinstance(value, (list, tuple)):
        value = "; ".join(str(item) for item in value)
    value = unicodedata.normalize("NFC", str(value if value is not None else ""))
    # Helvetica uses WinAnsi: preserve Western accents and the ellipsis. Avoid
    # ReportLab's silent fallback to black squares for unsupported characters.
    return " ".join(value.encode("cp1252", errors="replace").decode("cp1252").split())


def _fit_line(text, width, font="Helvetica", size=8, minimum=5.5):
    text = _text(text)
    measured = stringWidth(text, font, size)
    if measured > width:
        size = max(minimum, size * width / measured)
    if stringWidth(text, font, size) > width:
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if stringWidth(text[:mid] + "…", font, size) <= width:
                lo = mid
            else:
                hi = mid - 1
        text = text[:lo] + "…"
    return text, size


def _line(canvas, text, x, y, width, *, font="Helvetica", size=8):
    text, size = _fit_line(text, width, font, size)
    canvas.setFont(font, size)
    canvas.drawString(x, y, text)


def _rows(canvas, rows, x, top, width, height):
    """Fit vertically down to readable type, then mark any omitted rows."""
    if not rows:
        return
    leading = max(7.2, min(10.5, height / len(rows)))
    limit = max(1, int(height / leading))
    visible = list(rows[:limit])
    if len(rows) > limit:
        visible[-1] = ("…", True)
    for index, (text, bold) in enumerate(visible):
        _line(canvas, text, x, top - index * leading, width,
              font="Helvetica-Bold" if bold else "Helvetica", size=min(8, leading * .77))


def _crop_marks(canvas, x, y):
    canvas.setStrokeColor(colors.HexColor("#666666"))
    canvas.setLineWidth(.25)
    offset, length = .25 * mm, .65 * mm
    for cx in (x, x + CARD_WIDTH):
        for cy in (y, y + CARD_HEIGHT):
            dx = -1 if cx == x else 1
            dy = -1 if cy == y else 1
            canvas.line(cx + dx * offset, cy, cx + dx * (offset + length), cy)
            canvas.line(cx, cy + dy * offset, cx, cy + dy * (offset + length))


def _card(canvas, profile, x, y, words, country, numbers, lang, back=False):
    canvas.saveState()
    _crop_marks(canvas, x, y)
    canvas.translate(x, y)
    padding = 3 * mm
    width = CARD_WIDTH - 2 * padding
    bar_height = 7 * mm
    canvas.setFillColor(colors.HexColor("#8c2028"))
    canvas.rect(0, CARD_HEIGHT - bar_height, CARD_WIDTH, bar_height, stroke=0, fill=1)
    canvas.setFillColor(colors.white)
    title = words["contacts"] if back else words["title"]
    _line(canvas, title, padding, CARD_HEIGHT - 4.8 * mm, width,
          font="Helvetica-Bold", size=10)
    canvas.setFillColor(colors.HexColor("#171717"))
    if back:
        rows = []
        for contact in profile.get("contacts") or []:
            person = " - ".join(_text(contact.get(key)) for key in ("name", "relation") if contact.get(key))
            rows.append((person or words["empty"], True))
            rows.append((_text(contact.get("phone")) or words["empty"], False))
        if not rows:
            rows.append((words["empty"], False))
        local = [(emergency.label("title", lang) + " · " + country["name"], True)]
        if country["verify"]:
            local.append((words["verify"], True))
        for item in numbers:
            # Keep the number first so label truncation cannot remove it.
            local.append((item["number"] + "  " + item["label"], True))
            if item["note"]:
                local.append((item["note"], False))
        # Reserve the local directory first; contact overflow never pushes it off.
        available = CARD_HEIGHT - bar_height - 2 * padding
        local_height = min(available - 16, max(40, len(local) * 9))
        contact_height = available - local_height - 3
        top = CARD_HEIGHT - bar_height - padding - 5
        _rows(canvas, rows, padding, top, width, contact_height)
        top -= contact_height + 3
        _rows(canvas, local, padding, top, width, local_height)
    else:
        _line(canvas, profile["name"], padding, CARD_HEIGHT - bar_height - 6.5 * mm,
              width, font="Helvetica-Bold", size=15)
        rows = []
        for key in ("birth_date", "blood_type", "allergies", "medications", "conditions", "address", "notes"):
            value = _text(profile.get(key)) or words["empty"]
            rows.append((f"{words[key]}: {value}", key == "allergies"))
        _rows(canvas, rows, padding, CARD_HEIGHT - bar_height - 12 * mm,
              width, CARD_HEIGHT - bar_height - 14 * mm)
    canvas.restoreState()


def _layout(page_size):
    width, height = page_size
    columns = int((width - 2 * MARGIN + GAP) // (CARD_WIDTH + GAP))
    rows = int((height - 2 * MARGIN + GAP) // (CARD_HEIGHT + GAP))
    left = (width - columns * CARD_WIDTH - (columns - 1) * GAP) / 2
    bottom = (height - rows * CARD_HEIGHT - (rows - 1) * GAP) / 2
    return [(left + col * (CARD_WIDTH + GAP),
             bottom + (rows - row - 1) * (CARD_HEIGHT + GAP))
            for row in range(rows) for col in range(columns)]


def build_cards(profiles: list[dict], country_code: str, out_path, lang="en", paper="A4", *, copies=None) -> Path:
    """Write paired duplex sheets and return the output Path.

    With copies=None, cycle profiles to fill all sheets (ten cards on A4,
    eight on Letter). With a positive copies value, print that many of each
    profile, leaving unused positions blank. Large families get extra pairs.
    """
    profiles = list(profiles)
    if not profiles or any(not isinstance(p, dict) or not _text(p.get("name")) for p in profiles):
        raise ValueError("Provide at least one profile; each profile needs a nonempty name")
    if copies is not None and (isinstance(copies, bool) or not isinstance(copies, int) or copies < 1):
        raise ValueError("copies must be a positive integer or None")
    paper_name = str(paper).lower()
    if paper_name not in ("a4", "letter"):
        raise ValueError("paper must be A4 or Letter")
    page_size = A4 if paper_name == "a4" else letter
    slots = _layout(page_size)
    if copies is None:
        count = math.ceil(len(profiles) / len(slots)) * len(slots)
        cards = [profiles[index % len(profiles)] for index in range(count)]
    else:
        cards = [profile for _ in range(copies) for profile in profiles]
    country = emergency.numbers_for(country_code)
    numbers = emergency.flat_list(country_code, lang)
    words = _words(lang)
    output = Path(out_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    canvas = Canvas(str(output), pagesize=page_size, pageCompression=1)
    canvas.setTitle(words["title"])
    for start in range(0, len(cards), len(slots)):
        sheet = cards[start:start + len(slots)]
        for back in (False, True):
            canvas.setFillColor(colors.HexColor("#444444"))
            canvas.setFont("Helvetica", 6)
            canvas.drawCentredString(page_size[0] / 2, 4 * mm, PRINT_INSTRUCTIONS)
            for profile, (x, y) in zip(sheet, slots):
                if back:
                    x = page_size[0] - x - CARD_WIDTH
                _card(canvas, profile, x, y, words, country, numbers, lang, back)
            canvas.showPage()
    canvas.save()
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profiles", type=Path, help="JSON array of personal profiles")
    parser.add_argument("out", type=Path)
    parser.add_argument("--country", required=True)
    parser.add_argument("--lang", default="en")
    parser.add_argument("--paper", type=str.lower, choices=("a4", "letter"), default="a4")
    parser.add_argument("--copies", type=int, default=None)
    args = parser.parse_args(argv)
    profiles = json.loads(args.profiles.read_text(encoding="utf-8"))
    if not isinstance(profiles, list):
        parser.error("profiles JSON must be an array")
    try:
        output = build_cards(profiles, args.country, args.out, args.lang, args.paper, copies=args.copies)
    except ValueError as exc:
        parser.error(str(exc))
    print(output)


if __name__ == "__main__":
    main()
