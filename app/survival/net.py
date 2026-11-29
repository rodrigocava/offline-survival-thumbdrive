"""Small, stdlib-only HTTP helpers for public setup metadata.

No cookies, browser headers, machine identifiers or location are added. Callers
must supply only the public API parameters (and the user's explicit place query).
"""

import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

USER_AGENT = "SurvivalDrive/0.1 (offline kit setup)"


def get_text(url, params=None, timeout=30):
    """GET text, using the response charset or UTF-8; propagate HTTP errors."""
    if params:
        parts = urlsplit(url)
        query = "&".join(filter(None, (parts.query, urlencode(params, doseq=True))))
        url = urlunsplit(parts._replace(query=query))
    request = Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(4):
        try:
            with urlopen(request, timeout=timeout) as response:
                encoding = response.headers.get_content_charset() or "utf-8"
                return response.read().decode(encoding)
        except HTTPError as err:
            # download.kiwix.org answers 429 after a burst of listings; back off and retry.
            if err.code not in (429, 503) or attempt == 3:
                raise
            try:
                wait = min(float(err.headers.get("Retry-After") or 0), 30.0)
            except ValueError:
                wait = 0.0
            time.sleep(wait or (2, 5, 10)[attempt])


def get_json(url, params=None, timeout=30):
    """GET and decode JSON; propagate transport and decoding errors."""
    return json.loads(get_text(url, params=params, timeout=timeout))


def head_size(url):
    """Return Content-Length after redirects, or None if it is unavailable.

    A server that refuses HEAD is treated as having unknown size; no GET body is
    downloaded as a fallback. urllib follows normal HTTP redirects automatically.
    """
    request = Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(request, timeout=30) as response:
            value = response.headers.get("Content-Length")
            size = int(value) if value is not None else None
            return size if size is not None and size >= 0 else None
    except (HTTPError, URLError, OSError, ValueError):
        return None
