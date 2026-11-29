from copy import deepcopy
from pathlib import Path

import pytest

from survival import catalog

FIXTURE = Path(__file__).parent / "fixtures" / "kiwix-catalog.xml"
GB = 1_000_000_000


@pytest.fixture
def books(monkeypatch):
    calls = []

    def get_text(url, params):
        calls.append((url, params))
        return FIXTURE.read_text(encoding="utf-8")

    monkeypatch.setattr(catalog, "get_text", get_text)
    result = catalog.entries("eng")
    assert calls == [(catalog.CATALOG_URL, {"lang": "eng", "count": -1})]
    return result


def test_entries_realistic_atom_namespaces(books):
    assert len(books) == 10
    book = books[1]
    assert book == {
        "name": "wikipedia_en_all_maxi_2026-11",
        "title": "Wikipedia (English, all articles, with pictures)",
        "flavour": "maxi", "category": "wikipedia", "language": "eng",
        "updated": "2026-11-10T00:00:00Z", "size": 80 * GB,
        "url": "https://download.kiwix.org/zim/wikipedia/wikipedia_en_all_maxi_2026-11.zim",
    }
    assert books[2]["url"].startswith("https://download.kiwix.org/")
    assert books[3]["language"] == "eng"  # dc:language
    assert books[3]["category"] == "wikipedia"  # Atom term attribute
    assert all(not b["url"].endswith(".meta4") for b in books)


def test_entries_missing_size_relative_link_and_namespaced_extensions(monkeypatch):
    xml = '''<feed xmlns="http://www.w3.org/2005/Atom" xmlns:k="urn:kiwix">
      <entry><title>Travel</title><k:name>wikivoyage_pt_all</k:name>
      <k:language>por</k:language><k:flavour>maxi</k:flavour>
      <link rel="http://opds-spec.org/acquisition/open-access"
      href="/downloads/travel.zim.meta4?mirror=1" length="unknown"/></entry>
      <entry><title>Skip torrent-only</title>
      <link rel="http://opds-spec.org/acquisition/open-access" href="file.torrent"/></entry>
    </feed>'''
    monkeypatch.setattr(catalog, "get_text", lambda *args, **kwargs: xml)
    result = catalog.entries("por")
    assert len(result) == 1
    assert result[0]["url"] == "https://library.kiwix.org/downloads/travel.zim?mirror=1"
    assert result[0]["size"] is None
    assert result[0]["flavour"] == "maxi"


def test_entries_invalid_language_never_fetches(monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("invalid language must not make a request")

    monkeypatch.setattr(catalog, "get_text", fail)
    with pytest.raises(ValueError):
        catalog.entries("eng&query=private")


def test_suggest_curated_latest_and_does_not_mutate(books):
    original = deepcopy(books)
    choices = catalog.suggest(books)
    assert books == original
    assert len(choices) == 8
    assert not any("ted" in choice["key"] for choice in choices)
    assert [item["group"] for item in choices] == [
        "medicine", "wikivoyage", "wikipedia", "wikipedia", "wikipedia",
        "wiktionary", "how-to", "how-to",
    ]
    maxi = next(item for item in choices if item["key"] == "wikipedia_en_all_maxi")
    assert "2026-11" in maxi["url"]
    assert maxi["recommended"] is True
    assert all(not item["recommended"] for item in choices
               if item["group"] == "wikipedia" and item["flavour"] != "maxi")
    assert set(maxi) == {"key", "work", "title", "url", "size", "flavour", "recommended", "group"}


@pytest.mark.parametrize("budget,flavour", [(100, "maxi"), (40, "nopic"), (20, "mini"), (12, None), (0, None)])
def test_wikipedia_budget_fallback(books, budget, flavour):
    choices = catalog.suggest(books, budget * GB)
    recommended = [item for item in choices if item["recommended"]]
    assert sum(item["size"] for item in recommended) <= budget * GB
    wikipedia = [item for item in recommended if item["group"] == "wikipedia"]
    assert [item["flavour"] for item in wikipedia] == ([] if flavour is None else [flavour])


def test_priority_and_exact_budget_boundary(books):
    choices = catalog.suggest(books, 3 * GB)
    assert [item["group"] for item in choices if item["recommended"]] == ["medicine", "wikivoyage"]
    # Medicine and travel use 3 GB first; 33 GB then fits nopic exactly.
    choices = catalog.suggest(books, 33 * GB)
    assert [item["group"] for item in choices if item["recommended"]] == ["medicine", "wikivoyage", "wikipedia"]
    assert next(item for item in choices if item["group"] == "wikipedia" and item["recommended"])["flavour"] == "nopic"


def test_same_stable_name_newest_date_and_unknown_size():
    old = {"name": "wikimed_en_all", "title": "Medicine", "updated": "2025-01-01T00:00:00Z",
           "url": "https://example.test/old.zim", "size": 10}
    new = dict(old, updated="2026-01-01T00:00:00Z", url="https://example.test/new.zim", size=None)
    choices = catalog.suggest([new, old], 100)
    assert len(choices) == 1
    assert choices[0]["url"] == new["url"]
    assert choices[0]["recommended"] is False
    assert catalog.suggest([new])[0]["recommended"] is True
    assert catalog.suggest([]) == []
    with pytest.raises(ValueError):
        catalog.suggest([new], -1)


def test_medicine_named_as_wikipedia_is_prioritized():
    book = {"name": "wikipedia_en_medicine_maxi", "category": "wikipedia",
            "url": "https://example.test/medical.zim", "size": 10}
    assert catalog.suggest([book], 10)[0]["group"] == "medicine"
