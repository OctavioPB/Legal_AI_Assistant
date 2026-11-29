"""ADR-066: a law published as a new file name per reform is followed from its official listing."""

from __future__ import annotations

from app.ingestion.corpus import BY_KEY
from app.ingestion.listing import listed_links, newest_listed

PAGE_URL = "https://www.congresogto.gob.mx/codigos/codigo-civil-para-el-estado-de-guanajuato"
S3 = "https://congreso-gto.s3.amazonaws.com/uploads/reforma/pdf"
PATTERN = BY_KEY["CC_GTO"].listing_pattern or ""
# a trimmed copy of the real page (2026-11-28): dated decrees, older consolidations, the current one
PAGE = f"""<html><body>
<a href="{S3}/2767/19670514.pdf">1967</a>
<a href="{S3}/3183/CCG_REF_19Julio2021_Incluye_Acci_n.pdf">2021</a>
<a href="{S3}/3356/CCG_Ref_07Abril2022.pdf">2022</a>
<a href="{S3}/3689/CCG_REF_18Diciembre2025_DL113.pdf">2025</a>
<a href="https://congreso-gto.s3.amazonaws.com/transparencia/FormatoDerechosARCO.pdf">ARCO</a>
<a href="#top">arriba</a> <a href="javascript:void(0)">x</a>
</body></html>""".encode()


def test_the_registry_follows_guanajuato_from_its_listing() -> None:
    d = BY_KEY["CC_GTO"]
    assert d.listing_url == PAGE_URL and d.source_url is not None
    assert newest_listed(PAGE, PAGE_URL, PATTERN) == d.source_url  # today's file is the newest


def test_the_highest_order_wins_whatever_the_page_order_or_case() -> None:
    newer = f'<a href="{S3}/3700/ccg_ref_01Marzo2026.PDF">2026</a>'.encode()
    assert newest_listed(newer + PAGE, PAGE_URL, PATTERN) == f"{S3}/3700/ccg_ref_01Marzo2026.PDF"


def test_relative_and_escaped_links_are_resolved_and_noise_is_dropped() -> None:
    page = b'<a href="/codigos/x?a=1&amp;b=2">r</a><a href="#s">s</a><a href="mailto:a@b">m</a>'
    assert listed_links(page, PAGE_URL) == ["https://www.congresogto.gob.mx/codigos/x?a=1&b=2"]


def test_no_match_and_plain_http_give_nothing() -> None:
    assert newest_listed(b"<a href='/otra'>x</a>", PAGE_URL, PATTERN) is None
    http = PAGE.replace(b"https://congreso-gto", b"http://congreso-gto")
    assert newest_listed(http, PAGE_URL, PATTERN) is None
