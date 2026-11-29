import base64
import json
from pathlib import Path
import re
import subprocess
import sys
import zlib

import pytest
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth

from survival import cards


PROFILES = [
    {"name": "João da Silva", "birth_date": "1985-04-12", "blood_type": "O+",
     "allergies": "Penicilina", "medications": ["Medicamento A", "Medicamento B"],
     "conditions": "Asma", "address": "São Paulo", "notes": "Informação médica",
     "contacts": [{"name": "Ana", "relation": "Irmã", "phone": "+55 11 99999-0000"}]},
    {"name": "María José"},
]


def page_count(path):
    data = path.read_bytes()
    assert data.startswith(b"%PDF-")
    return len(re.findall(rb"/Type\s*/Page\b", data))


def content_streams(path):
    """Inspect ReportLab streams using only the standard library."""
    streams = []
    for match in re.finditer(rb"stream\r?\n(.*?)endstream", path.read_bytes(), re.S):
        raw = match[1].strip()
        if raw.endswith(b"~>"):
            raw = base64.a85decode(raw[:-2])
        streams.append(zlib.decompress(raw))
    return b"\n".join(streams)


@pytest.mark.parametrize("paper,capacity,page_size", [("A4", 10, A4), ("letter", 8, letter)])
def test_two_pages_fill_sheet_and_mirror_positions(tmp_path, monkeypatch, paper, capacity, page_size):
    drawn = []
    original = cards._card

    def record(canvas, profile, x, y, *args):
        drawn.append((profile["name"], x, y))
        return original(canvas, profile, x, y, *args)

    monkeypatch.setattr(cards, "_card", record)
    output = cards.build_cards(PROFILES, "br", tmp_path / "nested" / "cards.pdf", "pt", paper)
    assert isinstance(output, Path) and output.stat().st_size > 1000
    assert page_count(output) == 2
    assert len(drawn) == capacity * 2
    fronts, backs = drawn[:capacity], drawn[capacity:]
    assert {name for name, _, _ in fronts} == {p["name"] for p in PROFILES}
    for (name, x, y), (back_name, back_x, back_y) in zip(fronts, backs):
        assert name == back_name and y == back_y
        assert back_x == pytest.approx(page_size[0] - x - cards.CARD_WIDTH)
        # Include crop marks in the minimum printable margin.
        assert x - .9 * mm >= 8 * mm
        assert y - .9 * mm >= 8 * mm
        assert x + cards.CARD_WIDTH + .9 * mm <= page_size[0] - 8 * mm
        assert y + cards.CARD_HEIGHT + .9 * mm <= page_size[1] - 8 * mm
    assert cards.CARD_WIDTH == pytest.approx(85.6 * mm)
    assert cards.CARD_HEIGHT == pytest.approx(54 * mm)


def test_accents_localized_fields_numbers_and_instructions(tmp_path):
    output = cards.build_cards(PROFILES, "BR", tmp_path / "cards.pdf", "pt")
    content = content_streams(output)
    assert b"EMERG\\312NCIA" in content
    assert b"Jo\\343o da Silva" in content
    assert b"Nascimento" in content and b"Alergias" in content
    assert b"Contatos de emerg\\352ncia" in content
    assert all(number in content for number in (b"190", b"192", b"193", b"199", b"40199"))
    assert cards.PRINT_INSTRUCTIONS.encode() in content


def test_multiple_sheets_preserve_all_profiles(tmp_path, monkeypatch):
    names = []
    monkeypatch.setattr(cards, "_card", lambda c, p, *args: names.append(p["name"]))
    profiles = [{"name": f"Person {i}"} for i in range(11)]
    path = cards.build_cards(profiles, "US", tmp_path / "many.pdf")
    assert page_count(path) == 4
    assert set(names) == {p["name"] for p in profiles}
    assert len(names) == 40


def test_explicit_copies_leave_unused_slots_blank(tmp_path, monkeypatch):
    names = []
    monkeypatch.setattr(cards, "_card", lambda c, p, *args: names.append(p["name"]))
    path = cards.build_cards(PROFILES, "BR", tmp_path / "copies.pdf", copies=2)
    assert page_count(path) == 2
    assert len(names) == 8
    assert names.count(PROFILES[0]["name"]) == 4


@pytest.mark.parametrize("lang", ["en", "pt", "es", "fr", "de", "it", "pt-BR", "unknown"])
def test_long_text_and_many_contacts_fit(tmp_path, lang):
    profile = {key: "áéíóú " * 1000 for key in ("name", "birth_date", "blood_type", "allergies", "medications", "conditions", "address", "notes")}
    profile["contacts"] = [{"name": "X" * 300, "relation": "Y" * 300, "phone": "123" * 100}] * 50
    output = cards.build_cards([profile], "BR", tmp_path / "long.pdf", lang, copies=1)
    assert page_count(output) == 2
    assert b"\\205" in content_streams(output)  # WinAnsi ellipsis.
    fitted, size = cards._fit_line("X" * 1000, 100)
    assert fitted.endswith("…")
    assert stringWidth(fitted, "Helvetica", size) <= 100
    assert size >= 5.5


@pytest.mark.parametrize("country", ["ID", "ZZ"])
def test_unverified_warning_printed(tmp_path, country):
    output = cards.build_cards(PROFILES, country, tmp_path / "verify.pdf")
    assert b"VERIFY LOCAL NUMBERS" in content_streams(output)


@pytest.mark.parametrize("profiles,kwargs", [([], {}), ([{}], {}), ([{"name": " "}], {}), (PROFILES, {"paper": "legal"}), (PROFILES, {"copies": 0}), (PROFILES, {"copies": -1}), (PROFILES, {"copies": True}), (PROFILES, {"copies": 1.5})])
def test_invalid_input_does_not_write_pdf(tmp_path, profiles, kwargs):
    output = tmp_path / "invalid.pdf"
    with pytest.raises(ValueError):
        cards.build_cards(profiles, "BR", output, **kwargs)
    assert not output.exists()


def test_cli_from_app_cwd(tmp_path):
    profiles = tmp_path / "profiles.json"
    profiles.write_text(json.dumps(PROFILES, ensure_ascii=False), encoding="utf-8")
    output = tmp_path / "cli.pdf"
    app = Path(__file__).resolve().parents[1] / "app"
    result = subprocess.run([sys.executable, "-m", "survival.cards", str(profiles), str(output), "--country", "BR", "--lang", "pt", "--paper", "letter"], cwd=app, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert str(output) in result.stdout
    assert page_count(output) == 2
