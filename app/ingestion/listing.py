"""Find the newest official file of a law on its official listing page (ADR-066, ADR-069).

Some official sources publish each reform as a NEW file name (Guanajuato:
``uploads/reforma/pdf/3689/CCG_REF_18Diciembre2025_DL113.pdf``), so watching one fixed URL never
sees the next reform: the old file stays online. For such a source the registry names the official
page that links to every version (`CorpusDoc.listing_url`) and a pattern for the law's own links
(`CorpusDoc.listing_pattern`, with a numeric group ``order``); the watcher reads that page with the
same rules as any source (https, robots.txt) and follows the link with the highest ``order``.
Deterministic code only: no link matches -> a layout failure is reported (never a guess, never a
silent fallback to the old file); a link that is not https is refused.

ADR-069 adds what two state congresses need. Jalisco's list is ISO-8859-1 and links file names with
raw accents and spaces: the page is decoded by its own charset and every link is percent-encoded
as UTF-8, the form its official URLs take. Baja California lists its codes only after the page's
own form selects "CÓDIGOS VIGENTES" (an ASP.NET postback): `CorpusDoc.listing_form` names the
fields a browser sends; the watcher reads the page, keeps its hidden fields (``__VIEWSTATE``...)
and posts them back once to the same URL. Reading, never writing: the form only filters the list.
Standard library only (the canary imports it).
"""

from __future__ import annotations

import html
import json
import re
import urllib.parse

from app.ingestion.net import Fetcher, FetchResult

_HREF = re.compile(r"""href\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
_CHARSET = re.compile(rb"""charset\s*=\s*["']?([A-Za-z0-9_-]+)""", re.IGNORECASE)
_HIDDEN = re.compile(r"<input\b[^>]*>", re.IGNORECASE)
_ATTR = re.compile(r"""(\w+)\s*=\s*["']([^"']*)["']""")
# characters kept as they are when a link is percent-encoded (an existing %XX is kept too)
_SAFE = ":/?#[]@!$&'()*+,;=%~-._"


def decode(page: bytes) -> str:
    """UTF-8 when the bytes are UTF-8; otherwise the page's declared charset; else Latin-1."""
    try:
        return page.decode("utf-8")
    except UnicodeDecodeError:
        pass
    m = _CHARSET.search(page[:4096])
    if m:
        try:
            return page.decode(m.group(1).decode("ascii"))
        except (LookupError, UnicodeDecodeError):
            pass
    return page.decode("latin-1")


def canonical(url: str) -> str:
    """Percent-encode a link as UTF-8, the way the registry writes official URLs."""
    return urllib.parse.quote(url, safe=_SAFE)


def listed_links(page: bytes, base_url: str) -> list[str]:
    """Every href of the page, unescaped, made absolute against `base_url` and percent-encoded,
    in page order."""
    out: list[str] = []
    for m in _HREF.finditer(decode(page)):
        href = html.unescape(m.group(1)).strip()
        if href and not href.startswith(("#", "javascript:", "mailto:")):
            out.append(canonical(urllib.parse.urljoin(base_url, href)))
    return list(dict.fromkeys(out))


# ADR-125: a month written in Spanish, read by its first three letters ("JUL", "julio",
# "Septiembre" and the older "setiembre")
_MONTHS = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8, "sep": 9,
    "set": 9, "oct": 10, "nov": 11, "dic": 12,
}  # fmt: skip


def _order(m: re.Match[str]) -> int | None:
    """The rank of a matching link: its ``order`` group, or (ADR-123) a date written day, month,
    year in groups ``d``, ``m``, ``y`` ("CODIGOPENAL17122026" -> 20261217); a two-digit year is
    20yy. ADR-125: the month may be a Spanish name in group ``mon`` ("21noviembre2026"); a name
    that is no month gives None (the link is not ranked: never a guessed date). No group: 0."""
    g = m.groupdict()
    month: int | None = None
    if g.get("mon"):
        month = _MONTHS.get(g["mon"][:3].lower())
        if month is None:
            return None
    elif g.get("m"):
        month = int(g["m"])
    if g.get("y") and g.get("d") and month is not None:
        y = int(g["y"])
        return (2000 + y if y < 100 else y) * 10000 + month * 100 + int(g["d"])
    return int(g.get("order") or 0)


def newest_listed(page: bytes, base_url: str, pattern: str) -> str | None:
    """The matching https link with the highest ``order`` group; ties break by the URL itself.
    A pattern with no ``order`` group (a law with one file on its page, Tamaulipas) ranks them
    equal."""
    rx = re.compile(pattern, re.IGNORECASE)
    best: tuple[int, str] | None = None
    for url in listed_links(page, base_url):
        m = rx.search(url)
        if m is None or urllib.parse.urlsplit(url).scheme != "https":
            continue
        rank = _order(m)
        if rank is None:
            continue
        key = (rank, url)
        if best is None or key > best:
            best = key
    return best[1] if best else None


_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def api_listed(page: bytes, base_url: str, law_id: int, kind: str) -> str | None:
    """ADR-125: the current file of one law in Sonora's JSON list (`publico/ley`, read with
    ``expand=archivos``): the download link of the `kind` ("pdf" | "doc") file of the one
    record whose ``idLey`` is `law_id`. None (a layout failure, never a guess) when the answer is
    not that JSON, the list is cut short (``paginacion.total`` above the records returned), the
    law has no record or several, is repealed, or its file id is not a uuid."""
    try:
        data = json.loads(decode(page))
        records = data["resultado"]
        total = int(data["paginacion"]["total"])
    except (ValueError, KeyError, TypeError):
        return None
    if not isinstance(records, list) or total > len(records):
        return None
    mine = [r for r in records if isinstance(r, dict) and r.get("idLey") == law_id]
    if len(mine) != 1 or mine[0].get("abrogado"):
        return None
    uuid = (mine[0].get("archivos") or {}).get(kind)
    if not isinstance(uuid, str) or not _UUID.match(uuid):
        return None
    return urllib.parse.urljoin(base_url, "/publico/descarga?uuid=" + uuid)


def find_listed(
    page: bytes, base_url: str, pattern: str, api: tuple[int, str] | None = None
) -> str | None:
    """The file a law's listing points to now: the newest matching link of an HTML page, or
    (ADR-125) the law's record of a JSON list, which must match `pattern` too."""
    if api is None:
        return newest_listed(page, base_url, pattern)
    url = api_listed(page, base_url, *api)
    if url is None or urllib.parse.urlsplit(url).scheme != "https":
        return None
    return url if re.search(pattern, url, re.IGNORECASE) else None


def form_fields(page: bytes, overrides: dict[str, str]) -> dict[str, str]:
    """The page's hidden inputs (the state an ASP.NET postback needs) with `overrides` applied."""
    fields: dict[str, str] = {}
    for tag in _HIDDEN.findall(decode(page)):
        attrs = {k.lower(): html.unescape(v) for k, v in _ATTR.findall(tag)}
        if attrs.get("type", "").lower() == "hidden" and "name" in attrs:
            fields[attrs["name"]] = attrs.get("value", "")
    return {**fields, **overrides}


def read_listing(
    fetcher: Fetcher,
    url: str,
    form: dict[str, str] | None,
    cache: dict[tuple[str, tuple[tuple[str, str], ...]], FetchResult] | None = None,
) -> FetchResult:
    """The listing as the official site shows it: one GET, plus one POST of the page's own form
    when the list sits behind a selector. A refused or failed GET is returned as it came.

    ADR-111: several laws of a state share one listing page; a run passes `cache` so the page is
    read once per run, not once per law (one request per source, ADR-017)."""
    key = (url, tuple(sorted((form or {}).items())))
    if cache is not None and key in cache:
        return cache[key]
    first = fetcher.get(url)
    if form is None or not (200 <= first.status < 300) or first.body is None:
        res = first
    else:
        res = fetcher.get(url, form=form_fields(first.body, form))
    if cache is not None:
        cache[key] = res
    return res


__all__ = [
    "api_listed", "canonical", "decode", "find_listed", "form_fields", "listed_links",
    "newest_listed", "read_listing",
]  # fmt: skip


def detection(page: bytes, base_url: str, pattern: str, held: str) -> tuple[str, list[str]]:
    """ADR-114 (detect only): compare the held file with what the official listing links.

    Returns ("layout", []) when no link matches the law's pattern, ("unchanged", [held]) when
    the held file is the only match, else ("detected", the matches that are not the held file,
    page order); a PINNED source (pattern = the held URL itself) is "detected" with no matches
    when it is gone.
    Never decides which file is newer (a name's version token is not an order): any other
    matching link, or the held one gone, is a signal for a person. Nothing is fetched."""
    rx = re.compile(pattern, re.IGNORECASE)
    hits = [
        u for u in listed_links(page, base_url)
        if rx.search(u) and urllib.parse.urlsplit(u).scheme == "https"
    ]  # fmt: skip
    if not hits:
        # a source whose names are opaque hashes pins the held file as its own pattern: its
        # disappearance from a page that still lists files is the signal (a reform renames it)
        if pattern == re.escape(held) and listed_links(page, base_url):
            return "detected", []
        return "layout", []
    others = [u for u in hits if u != held]
    return ("detected", others) if others else ("unchanged", [held])
