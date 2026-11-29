import json
import re

import pytest

from survival import emergency


REQUIRED = set("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE IS LI NO GB US CA MX AR BO BR CL CO EC GY PY PE SR UY VE JP KR CN IN AU NZ ZA NG EG TR IL RU UA ID PH TH VN".split())


def test_directory_schema_and_coverage():
    data = emergency.load()
    assert data["_meta"]["updated"] == "2026-11-29"
    assert "GSM" in data["_meta"]["mobile_note"]
    assert REQUIRED <= data["countries"].keys()
    for code, country in data["countries"].items():
        assert re.fullmatch(r"[A-Z]{2}", code)
        assert {"name", "police", "ambulance", "fire", "general", "other", "verify"} <= country.keys()
        assert isinstance(country["name"], str) and country["name"]
        assert type(country["verify"]) is bool
        for category in ("police", "ambulance", "fire", "general", "other"):
            assert isinstance(country[category], list)
            for item in country[category]:
                number = item["number"] if category == "other" else item
                assert isinstance(number, str) and re.fullmatch(r"[0-9]+", number)
                if category == "other":
                    assert isinstance(item["label"], str) and item["label"]
                    assert isinstance(item.get("note", ""), str)
        if country["verify"]:
            assert not any(country[key] for key in ("general", "police", "ambulance", "fire", "other"))


def test_load_custom_path_and_independent_of_cwd(tmp_path, monkeypatch):
    expected = {"_meta": {}, "countries": {}}
    path = tmp_path / "local.json"
    path.write_text(json.dumps(expected), encoding="utf-8")
    assert emergency.load(path) == expected
    monkeypatch.chdir(tmp_path)
    assert emergency.load()["countries"]["BR"]["police"] == ["190"]


@pytest.mark.parametrize("code", ["br", "Br", " BR "])
def test_country_normalization_and_no_shared_mutation(code):
    result = emergency.numbers_for(code)
    assert result["name"] == "Brazil"
    result["police"].append("12345")
    assert emergency.numbers_for("BR")["police"] == ["190"]


@pytest.mark.parametrize("code", ["ZZ", "", None])
def test_unknown_fallback_is_explicitly_unverified(code):
    result = emergency.numbers_for(code)
    assert result["verify"] is True
    assert result["general"] == ["112"]
    assert "may not connect" in result["note"]
    assert emergency.flat_list(code)[0]["note"] == result["note"]


@pytest.mark.parametrize("lang", ["en", "pt", "es", "fr", "de", "it"])
def test_labels_complete(lang):
    assert set(emergency.LABELS[lang]) == {"police", "ambulance", "fire", "general", "other", "title"}
    assert all(emergency.label(key, lang) for key in emergency.LABELS["en"])


def test_label_fallbacks_and_accents():
    assert emergency.label("police", "pt-BR") == "Polícia"
    assert emergency.label("ambulance", "es") == "Ambulancia"
    assert emergency.label("title", "unavailable") == "Emergency numbers"
    assert emergency.label("unknown", "pt") == "unknown"
    assert emergency.label("fire", None) == "Fire"


def test_flat_list_order_and_sms_qualification():
    rows = emergency.flat_list("BR", "pt")
    assert [row["number"] for row in rows] == ["190", "192", "193", "199", "188", "40199"]
    assert rows[0]["label"] == "Polícia"
    assert rows[-1]["note"] == "SMS your CEP (postcode) to subscribe"
    assert all(set(row) == {"label", "number", "note"} for row in rows)
    assert emergency.flat_list("CH", "en")[0]["number"] == "112"


def test_no_universal_112_assumption_or_fabricated_verified_numbers():
    assert emergency.numbers_for("NO")["general"] == []
    assert emergency.numbers_for("NO")["police"] == ["112"]
    assert emergency.numbers_for("KR")["general"] == []
    assert emergency.numbers_for("AU")["general"] == ["000"]
    assert emergency.flat_list("ID", "en") == []
    assert emergency.flat_list("ZA", "en")[-1]["note"].startswith("From mobile phones only")
