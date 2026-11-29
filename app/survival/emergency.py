"""Conservative, local-only emergency telephone directory."""

from copy import deepcopy
import json
from pathlib import Path


LABELS = {
    "en": dict(zip(("police", "ambulance", "fire", "general", "other", "title"),
                   ("Police", "Ambulance", "Fire", "All emergencies", "Other", "Emergency numbers"))),
    "pt": dict(zip(("police", "ambulance", "fire", "general", "other", "title"),
                   ("Polícia", "Ambulância", "Bombeiros", "Emergências", "Outros", "Números de emergência"))),
    "es": dict(zip(("police", "ambulance", "fire", "general", "other", "title"),
                   ("Policía", "Ambulancia", "Bomberos", "Emergencias", "Otros", "Números de emergencia"))),
    "fr": dict(zip(("police", "ambulance", "fire", "general", "other", "title"),
                   ("Police", "Ambulance", "Pompiers", "Toutes urgences", "Autres", "Numéros d'urgence"))),
    "de": dict(zip(("police", "ambulance", "fire", "general", "other", "title"),
                   ("Polizei", "Rettungsdienst", "Feuerwehr", "Allgemeiner Notruf", "Sonstige", "Notrufnummern"))),
    "it": dict(zip(("police", "ambulance", "fire", "general", "other", "title"),
                   ("Polizia", "Ambulanza", "Vigili del fuoco", "Emergenze", "Altri", "Numeri di emergenza"))),
}


def load(path=None) -> dict:
    """Read a fresh directory, independent of the current working directory."""
    path = Path(path) if path is not None else Path(__file__).resolve().parent.parent / "data" / "emergency_numbers.json"
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def numbers_for(country_code) -> dict:
    """Return independent country data, or an explicitly unverified fallback."""
    code = str(country_code or "").strip().upper()
    country = load()["countries"].get(code)
    if country is not None:
        return deepcopy(country)
    return {
        "name": code or "Unknown country", "police": [], "ambulance": [],
        "fire": [], "general": ["112"], "other": [], "verify": True,
        "note": "Unverified fallback: 112 may not connect here. Verify local emergency numbers.",
    }


def label(key, lang="en") -> str:
    """Look up a label; accept language tags such as pt-BR and fr_CA."""
    language = str(lang or "en").lower().replace("_", "-").split("-")[0]
    return LABELS.get(language, LABELS["en"]).get(key, LABELS["en"].get(key, key))


def flat_list(country_code, lang="en") -> list[dict]:
    """General, police, medical, fire, then named additional services.

    Country advisories travel with the first number so callers cannot lose
    qualifications when displaying just the flattened directory.
    """
    country = numbers_for(country_code)
    rows = [
        {"label": label(category, lang), "number": number, "note": ""}
        for category in ("general", "police", "ambulance", "fire")
        for number in country[category]
    ]
    rows.extend({"label": item["label"], "number": item["number"], "note": item.get("note", "")}
                for item in country["other"])
    if rows and country.get("note"):
        rows[0]["note"] = " ".join(filter(None, (country["note"], rows[0]["note"])))
    return rows
