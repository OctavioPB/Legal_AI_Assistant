"""Find the newest official file of a law on its official listing page (ADR-066).

Some official sources publish each reform as a NEW file name (Guanajuato:
``uploads/reforma/pdf/3689/CCG_REF_18Diciembre2025_DL113.pdf``), so watching one fixed URL never
sees the next reform: the old file stays online. For such a source the registry names the official
page that links to every version (`CorpusDoc.listing_url`) and a pattern for the law's own links
(`CorpusDoc.listing_pattern`, with a numeric group ``order``); the watcher reads that page with the
same rules as any source (https, robots.txt, one request) and follows the link with the highest
``order``. Deterministic code only: no link matches -> a layout failure is reported (never a guess,
never a silent fallback to the old file); a link that is not https is refused.
"""

from __future__ import annotations

import html
import re
import urllib.parse

_HREF = re.compile(r"""href\s*=\s*["']([^"']+)["']""", re.IGNORECASE)


def listed_links(page: bytes, base_url: str) -> list[str]:
    """Every href of the page, unescaped and made absolute against `base_url`, in page order."""
    text = page.decode("utf-8", "replace")
    out: list[str] = []
    for m in _HREF.finditer(text):
        href = html.unescape(m.group(1)).strip()
        if href and not href.startswith(("#", "javascript:", "mailto:")):
            out.append(urllib.parse.urljoin(base_url, href))
    return list(dict.fromkeys(out))


def newest_listed(page: bytes, base_url: str, pattern: str) -> str | None:
    """The matching https link with the highest ``order`` group; ties break by the URL itself."""
    rx = re.compile(pattern, re.IGNORECASE)
    best: tuple[int, str] | None = None
    for url in listed_links(page, base_url):
        m = rx.search(url)
        if m is None or urllib.parse.urlsplit(url).scheme != "https":
            continue
        key = (int(m.group("order")), url)
        if best is None or key > best:
            best = key
    return best[1] if best else None


__all__ = ["listed_links", "newest_listed"]
