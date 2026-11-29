"""ADR-066: a law published as a new file name per reform is followed from its official listing."""

from __future__ import annotations

from app.ingestion.corpus import BY_KEY
from app.ingestion.listing import decode, form_fields, listed_links, newest_listed, read_listing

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


# ── ADR-069: Jalisco (ISO-8859-1, raw accents) and Baja California (a form postback) ────────────
JAL = BY_KEY["CC_JAL"]
BC = BY_KEY["CC_BC"]
# trimmed from the real Listado'2.cfm (2026-11-29): the current code, the previous one, another code
JAL_PAGE = (
    '<meta http-equiv="Content-Type" content="text/html; charset=iso-8859-1">'
    '<a href="../legislacion/C\u00f3digos/Documentos_PDF-C\u00f3digos/C\u00f3digo Civil del Estado de Jalisco-240626.pdf">pdf</a>'
    '<a href="../legislacion/C\u00f3digos/Documentos_PDF-C\u00f3digos/C\u00f3digo Civil del Estado de Jalisco (anterior) .pdf">ant</a>'
    '<a href="../legislacion/C\u00f3digos/Documentos_PDF-C\u00f3digos/C\u00f3digo de Procedimientos Civiles del Estado de Jalisco-250424.pdf">cpc</a>'
).encode("latin-1")


def test_jalisco_is_decoded_by_its_charset_and_its_link_matches_the_official_url() -> None:
    assert JAL.listing_url and JAL.listing_pattern
    assert newest_listed(JAL_PAGE, JAL.listing_url, JAL.listing_pattern) == JAL.source_url


def test_decode_prefers_utf8_then_the_declared_charset() -> None:
    assert decode("C\u00f3digo".encode()) == "C\u00f3digo"
    assert decode(JAL_PAGE).count("C\u00f3digo Civil") == 2


# trimmed from the real BC page after the postback: the form's hidden state and the codes table
BC_FORM_PAGE = (
    b'<form method="post" action="./Leyes" id="form1">'
    b'<input type="hidden" name="__VIEWSTATE" id="__VIEWSTATE" value="/wEPDwUK&amp;x" />'
    b'<input type="hidden" name="__EVENTVALIDATION" id="__EVENTVALIDATION" value="ev1" />'
    b'<input type="hidden" name="__EVENTTARGET" id="__EVENTTARGET" value="" />'
    b'<select name="ctl00$MainContent$ddl_legislatura"><option selected="selected" value="1">LEYES'
    b' VIGENTES</option><option value="2">C&#211;DIGOS VIGENTES</option></select>'
)
BC_CODES = (
    b'<a href="../Documentos/ProcesoParlamentario/Leyes/TOMO_III/20261113_CODCIVIL.PDF">pdf</a>'
    b'<a href="../Documentos/ProcesoParlamentario/Leyes/TOMO_III/20261113_CODCIVIL.DOC">doc</a>'
    b'<a href="../Documentos/ProcesoParlamentario/Leyes/TOMO_III/20250101_CODPENAL.PDF">penal</a>'
)


def test_the_bc_form_keeps_its_hidden_state_and_selects_the_codes() -> None:
    fields = form_fields(BC_FORM_PAGE, dict(BC.listing_form or ()))
    assert fields["__VIEWSTATE"] == "/wEPDwUK&x" and fields["__EVENTVALIDATION"] == "ev1"
    assert fields["__EVENTTARGET"] == "ctl00$MainContent$ddl_legislatura"
    assert fields["ctl00$MainContent$ddl_legislatura"] == "2"


def test_the_bc_codes_list_gives_todays_file() -> None:
    assert BC.listing_url and BC.listing_pattern
    assert newest_listed(BC_CODES, BC.listing_url, BC.listing_pattern) == BC.source_url
    newer = (
        BC_CODES
        + b'<a href="../Documentos/ProcesoParlamentario/Leyes/TOMO_III/20270301_CODCIVIL.PDF">n</a>'
    )
    assert newest_listed(newer, BC.listing_url, BC.listing_pattern).endswith(
        "20270301_CODCIVIL.PDF"
    )  # type: ignore[union-attr]


def test_read_listing_posts_the_form_only_after_a_good_get() -> None:
    from app.ingestion.net import FetchResult
    from tests.lawtext import FakeFetcher, ok

    url = BC.listing_url or ""
    f = FakeFetcher({url: ok(BC_FORM_PAGE), f"POST {url}": ok(BC_CODES)})
    assert read_listing(f, url, dict(BC.listing_form or ())).body == BC_CODES
    assert [c[0] for c in f.calls] == ["GET", "POST"] and f.forms[0]["__VIEWSTATE"] == "/wEPDwUK&x"
    blocked = FakeFetcher({url: FetchResult(403, error="forbidden")})
    assert read_listing(blocked, url, {"a": "b"}).status == 403 and blocked.forms == []
