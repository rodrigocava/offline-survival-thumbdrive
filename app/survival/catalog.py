"""Read Kiwix's Atom/OPDS catalog and curate setup library choices."""

from datetime import datetime, timezone
import re
from urllib.parse import urljoin, urlsplit, urlunsplit
import xml.etree.ElementTree as ET

from .net import get_text

CATALOG_URL = "https://library.kiwix.org/catalog/v2/entries"
ACQUISITION = "http://opds-spec.org/acquisition/open-access"


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _size(value):
    try:
        result = int(value)
        return result if result >= 0 else None
    except (TypeError, ValueError):
        return None


def entries(lang3):
    """Fetch downloadable books in one ISO 639-3 language.

    Atom elements may use a default namespace; Kiwix extension elements are
    accepted with or without namespaces, as are dc:language and category terms.
    Missing/invalid acquisition lengths are represented by None, never zero.
    """
    if not re.fullmatch(r"[a-z]{3}", lang3):
        raise ValueError("lang3 must be a lowercase ISO 639-3 code")
    root = ET.fromstring(get_text(CATALOG_URL, params={"lang": lang3, "count": -1}))
    books = []
    for entry in root.iter():
        if _local(entry.tag) != "entry":
            continue
        fields = {}
        links = []
        for child in entry:
            tag = _local(child.tag)
            if tag == "link" and ACQUISITION in child.get("rel", "").split():
                links.append(child)
            elif tag == "category":
                fields.setdefault(tag, child.get("term") or (child.text or "").strip())
            elif tag in {"title", "name", "flavour", "language", "updated"}:
                fields[tag] = "".join(child.itertext()).strip()
        for link in links:
            href = link.get("href")
            if not href:
                continue
            parts = urlsplit(urljoin(CATALOG_URL, href))
            if parts.scheme not in {"http", "https"}:
                continue
            if parts.path.endswith(".meta4"):
                parts = parts._replace(path=parts.path[:-6])
            if not parts.path.endswith(".zim"):
                continue
            url = urlunsplit(parts)
            name = fields.get("name") or parts.path.rsplit("/", 1)[-1][:-4]
            books.append({
                "title": fields.get("title") or name,
                "name": name, "flavour": fields.get("flavour", ""),
                "category": fields.get("category", ""),
                "language": fields.get("language", lang3),
                "updated": fields.get("updated", ""),
                "size": _size(link.get("length")), "url": url,
            })
            break
    return books


def _edition_name(name):
    # Some catalog versions include the snapshot date in <name>, others do not.
    return re.sub(r"_\d{4}-\d{2}(?:-\d{2})?$", "", name)


def _date_key(book):
    try:
        value = datetime.fromisoformat(book.get("updated", "").replace("Z", "+00:00"))
        stamp = value.replace(tzinfo=value.tzinfo or timezone.utc).timestamp()
    except (ValueError, TypeError, OverflowError):
        stamp = float("-inf")
    # The filename date also breaks ties when feeds omit <updated>.
    return stamp, book.get("name", ""), book.get("url", "")


def _group(book):
    name = _edition_name(book["name"]).lower()
    category = book.get("category", "").lower()
    parts = name.split("_")
    project = parts[0]
    # Medicine: WikiMed/mdwiki or Wikipedia's medicine subset – not e.g. TED medicine videos.
    if project in {"wikimed", "mdwiki"} or (project == "wikipedia" and "medicine" in parts):
        return "medicine"
    if project in {"wikihow", "ifixit"}:
        return "how-to"
    # Main reference works: only the complete ("_all_") editions; topic subsets
    # (wikipedia_pt_football, …) are noise for a survival kit.
    if project in ("wikivoyage", "wiktionary", "wikipedia") and "all" in parts:
        return project
    return None


def suggest(books, budget_bytes=None):
    """Return newest curated variants, with a greedy budget recommendation.

    All matching variants remain visible for manual selection. Recommend at most
    one Wikipedia edition (maxi, nopic, mini) after medicine and travel; recommend
    other projects in order: medicine, travel, Wikipedia, dictionary, how-to.
    Unknown sizes cannot be recommended against a finite budget. Input is not
    modified and sizes/budgets are bytes, not GB.
    """
    if budget_bytes is not None and budget_bytes < 0:
        raise ValueError("budget_bytes must be nonnegative")
    newest = {}
    for book in books:
        if not book.get("name") or not book.get("url"):
            continue
        # The catalog's <name> has no flavour (wikipedia_pt_all is maxi, nopic AND mini),
        # so the newest book is tracked per (name, flavour).
        key = (_edition_name(book["name"]), (book.get("flavour") or "").lower())
        if key not in newest or _date_key(book) > _date_key(newest[key]):
            newest[key] = book
    priorities = {"medicine": 0, "wikivoyage": 1, "wikipedia": 2,
                  "wiktionary": 3, "how-to": 4}
    flavours = {"maxi": 0, "nopic": 1, "mini": 2}
    choices = []
    for (work, flavour), book in newest.items():
        group = _group(book)
        if group is None:
            continue
        tail = work.rsplit("_", 1)[-1]
        if tail in flavours and (not flavour or flavour == tail):   # some feeds repeat it in the name
            work, flavour = work.rsplit("_", 1)
        key = f"{work}_{flavour}" if flavour else work
        choices.append({
            "key": key, "work": work, "title": book.get("title") or key, "url": book["url"],
            "size": _size(book.get("size")), "flavour": flavour,
            "recommended": False, "group": group,
        })
    choices.sort(key=lambda item: (priorities[item["group"]],
                                  flavours.get(item["flavour"], 3), item["key"]))
    remaining = budget_bytes
    chosen = set()   # one flavour (maxi > nopic > mini) per work
    for choice in choices:
        work = choice["work"]
        if work in chosen:
            continue
        size = choice["size"]
        if remaining is not None and (size is None or size > remaining):
            continue
        choice["recommended"] = True
        if remaining is not None:
            remaining -= size
        chosen.add(work)
    return choices
