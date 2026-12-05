import json
import re
from pathlib import Path


GUIDES_PATH = Path(__file__).resolve().parents[1] / "app" / "data" / "guides.json"
LANGUAGES = {"en", "pt", "es"}
ID_PATTERN = re.compile(r"[a-z0-9-]+")
REQUIRED = {
    "now": [
        "call-for-help", "cpr", "bleeding", "choking", "burns",
        "unconscious-breathing", "heat", "safe-water", "power-outage",
        "flood", "landslide", "fire", "earthquake", "gas-leak",
    ],
    "prepare": [
        "water-store", "food-store", "go-bag", "home-kit", "first-aid-kit",
        "documents", "power-light", "communication-plan", "special-needs",
    ],
    "keep": [
        "phone", "battery", "print", "radio", "maintain", "vault-backup", "drill",
    ],
}


def load_guides():
    return json.loads(GUIDES_PATH.read_text(encoding="utf-8"))


def assert_localized(value, location):
    assert isinstance(value, dict), location
    assert set(value) == LANGUAGES, location
    for language, text in value.items():
        assert isinstance(text, str) and text.strip(), f"{location}.{language}"


def walk(value, location="root"):
    yield location, value
    if isinstance(value, dict):
        for key, child in value.items():
            yield from walk(child, f"{location}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk(child, f"{location}[{index}]")


def test_version_and_required_section_order():
    data = load_guides()
    assert type(data["version"]) is int and data["version"] == 1
    assert isinstance(data["sections"], list)
    expected = [
        (section_id, group)
        for group, section_ids in REQUIRED.items()
        for section_id in section_ids
    ]
    assert [(section["id"], section["group"]) for section in data["sections"]] == expected


def test_section_schema_and_unique_ids():
    sections = load_guides()["sections"]
    ids = [section["id"] for section in sections]
    assert len(ids) == len(set(ids))
    required_fields = {"id", "kind", "icon", "group", "title", "intro", "items"}
    kinds = {"now": "guide", "prepare": "list", "keep": "tip"}
    for section in sections:
        assert required_fields <= section.keys(), section["id"]
        assert section.keys() <= required_fields | {"warning"}, section["id"]
        assert ID_PATTERN.fullmatch(section["id"]), section["id"]
        assert section["group"] in kinds, section["id"]
        assert section["kind"] == kinds[section["group"]], section["id"]
        assert isinstance(section["icon"], str) and section["icon"].strip(), section["id"]
        assert_localized(section["title"], f"{section['id']}.title")
        assert_localized(section["intro"], f"{section['id']}.intro")
        if "warning" in section:
            assert_localized(section["warning"], f"{section['id']}.warning")
        assert isinstance(section["items"], list) and section["items"], section["id"]
        if section["kind"] == "guide":
            assert len(section["items"]) >= 3, section["id"]


def test_item_schema_and_unique_kebab_ids():
    for section in load_guides()["sections"]:
        ids = []
        for item in section["items"]:
            assert {"id", "text"} <= item.keys(), section["id"]
            assert item.keys() <= {"id", "text", "note"}, section["id"]
            assert isinstance(item["id"], str) and ID_PATTERN.fullmatch(item["id"]), item
            ids.append(item["id"])
            location = f"{section['id']}.{item['id']}"
            assert_localized(item["text"], f"{location}.text")
            if "note" in item:
                assert_localized(item["note"], f"{location}.note")
        assert len(ids) == len(set(ids)), section["id"]


def test_every_localized_object_recursively():
    for location, value in walk(load_guides()):
        if isinstance(value, dict) and LANGUAGES.intersection(value):
            assert_localized(value, location)


def test_no_http_in_any_string():
    for location, value in walk(load_guides()):
        if isinstance(value, str):
            assert "http" not in value.casefold(), location
        elif isinstance(value, dict):
            assert all("http" not in key.casefold() for key in value), location
