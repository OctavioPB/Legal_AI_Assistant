"""A matter's own work on its documents (ADR-085, ADR-086): links from a document's units to the
law, and a search over everything the matter holds. Both read and write under the caller's RLS with
the user anchor, so a member sees what the matter shows and nobody else sees anything (ADR-018/025).

No model is called here: a link is the lawyer's statement, stored as the lawyer wrote it; the search
is lexical (Postgres full text with the corpus's own `legal_es` / `legal_en` configurations).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection, text

from app.api.deps import PrincipalDep, StateDep
from app.corpus.lineage import successions
from app.db.session import tenant_transaction

router = APIRouter(prefix="/matters")
search_router = APIRouter(prefix="/matters-search")  # not under /matters/{id}: ADR-090

_CITE = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$"


# ── links (ADR-085) ────────────────────────────────────────────────────────────────────────────
class LinkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_cite_id: str = Field(pattern=_CITE)
    law_cite_id: str = Field(pattern=_CITE)
    note: str = Field(default="", max_length=2000)


class Link(BaseModel):
    id: uuid.UUID
    document_cite_id: str
    document_citation: str | None  # None: the document was deleted since
    document_title: str | None
    law_cite_id: str
    law_citation: str | None
    note: str
    created_by: str
    created_at: datetime
    # the reform lineage of the law side (ADR-017): what happened to it since it was linked
    change: Literal["amended", "derogated", "removed"] | None = None
    current_cite_id: str | None = None
    changed_on: date | None = None


def _visible_matter(conn: Connection, matter_id: uuid.UUID) -> None:
    if not conn.execute(text("SELECT 1 FROM matters WHERE id = :m"), {"m": matter_id}).first():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "matter not found")


def list_links(conn: Connection, matter_id: uuid.UUID) -> list[Link]:
    rows = conn.execute(
        text(
            "SELECT l.id, l.document_cite_id, dc.citation_string AS document_citation, "
            "f.title AS document_title, l.law_cite_id, lc.citation_string AS law_citation, "
            "coalesce(l.note, '') AS note, u.display_name, l.created_at "
            "FROM matter_links l JOIN users u ON u.id = l.created_by "
            "LEFT JOIN chunks dc ON dc.cite_id = l.document_cite_id AND dc.matter_id = l.matter_id "
            "LEFT JOIN client_files f ON f.document_id = dc.document_id "
            "LEFT JOIN chunks lc ON lc.cite_id = l.law_cite_id AND lc.matter_id IS NULL "
            "WHERE l.matter_id = :m ORDER BY l.created_at DESC, l.id"
        ),
        {"m": matter_id},
    ).all()
    succ = successions(conn, [r.law_cite_id for r in rows])
    out: list[Link] = []
    for r in rows:
        s = succ.get(r.law_cite_id)
        changed = s is not None and s.change in ("amended", "derogated", "removed")
        out.append(
            Link(
                id=r.id,
                document_cite_id=r.document_cite_id,
                document_citation=r.document_citation,
                document_title=r.document_title,
                law_cite_id=r.law_cite_id,
                law_citation=r.law_citation,
                note=r.note,
                created_by=r.display_name,
                created_at=r.created_at,
                change=s.change if changed and s is not None else None,  # type: ignore[arg-type]
                current_cite_id=s.current if changed and s is not None else None,
                changed_on=s.published_on if changed and s is not None else None,
            )
        )
    return out


@router.post("/{matter_id}/links", response_model=Link, status_code=status.HTTP_201_CREATED)
def create_link(matter_id: uuid.UUID, body: LinkIn, p: PrincipalDep, st: StateDep) -> Link:
    """Tie a unit of one of THIS matter's documents to a unit of the law. Both must exist and be
    visible to the caller; a unit of another matter's document never qualifies (ADR-025)."""
    with tenant_transaction(st.engine, p.tenant_id, user_id=p.user_id) as conn:
        _visible_matter(conn, matter_id)
        if not conn.execute(
            text(
                "SELECT 1 FROM chunks WHERE cite_id = :c AND matter_id = :m AND NOT is_navigation"
            ),
            {"c": body.document_cite_id, "m": matter_id},
        ).first():
            raise HTTPException(status.HTTP_404_NOT_FOUND, "document unit not found in this matter")
        if (
            body.law_cite_id.upper().startswith("CF-")
            or not conn.execute(
                text(
                    "SELECT 1 FROM chunks WHERE cite_id = :c AND matter_id IS NULL "
                    "AND tenant_id = public_corpus_id() AND NOT is_navigation"
                ),
                {"c": body.law_cite_id},
            ).first()
        ):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "law unit not found")
        link_id = conn.execute(
            text(
                "INSERT INTO matter_links (tenant_id, matter_id, document_cite_id, law_cite_id, "
                "note, created_by) VALUES (:t, :m, :d, :l, NULLIF(:n, ''), :u) "
                "ON CONFLICT (matter_id, document_cite_id, law_cite_id) DO UPDATE "
                "SET note = coalesce(EXCLUDED.note, matter_links.note) RETURNING id"
            ),
            {
                "t": p.tenant_id, "m": matter_id, "d": body.document_cite_id,
                "l": body.law_cite_id, "n": body.note.strip(), "u": p.user_id,
            },
        ).scalar_one()  # fmt: skip
        conn.execute(text("UPDATE matters SET updated_at = now() WHERE id = :m"), {"m": matter_id})
        return next(x for x in list_links(conn, matter_id) if x.id == link_id)


@router.delete("/{matter_id}/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_link(
    matter_id: uuid.UUID, link_id: uuid.UUID, p: PrincipalDep, st: StateDep
) -> Response:
    with tenant_transaction(st.engine, p.tenant_id, user_id=p.user_id) as conn:
        _visible_matter(conn, matter_id)
        n = conn.execute(
            text("DELETE FROM matter_links WHERE id = :l AND matter_id = :m"),
            {"l": link_id, "m": matter_id},
        ).rowcount
        if not n:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "link not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ── search (ADR-086) ───────────────────────────────────────────────────────────────────────────
HitKind = Literal["document", "note", "link", "source", "message"]
_OPEN, _CLOSE = "\u0001", "\u0002"  # match markers: the page shows them as highlights, as text
_HEADLINE = f"StartSel={_OPEN}, StopSel={_CLOSE}, MaxWords=28, MinWords=10, MaxFragments=2"


class SearchHit(BaseModel):
    kind: HitKind
    title: str  # a document's title, a law's citation, "nota", a conversation's title
    snippet: str  # the source's own words; matches wrapped in \u0001 ... \u0002
    cite_id: str | None = None  # document and law units: open them in the source viewer
    conversation_id: uuid.UUID | None = None
    matter_id: uuid.UUID | None = None  # ADR-090: the matter it belongs to
    matter_title: str | None = None  # filled when the search spans every matter
    conversation_kind: Literal["chat", "research", "case"] | None = None
    rank: float


class SearchResult(BaseModel):
    query: str
    hits: list[SearchHit]
    truncated: bool


def _q(cfg: str) -> str:
    return f"websearch_to_tsquery('{cfg}', :q)"


# Both configurations: a matter can hold Spanish and English documents, and the user may search in
# either language. `||` is OR between the two parsed queries.
_TSQ = f"({_q('legal_es')} || {_q('legal_en')})"
_DOC_TSV = "to_tsvector('legal_es', {col}) || to_tsvector('legal_en', {col})"


def search_matter(
    conn: Connection, matter_id: uuid.UUID | None, query: str, limit: int
) -> SearchResult:
    """Every kind of thing the matter holds, ranked by Postgres full text; read under RLS.
    `matter_id=None` (ADR-090): every matter the caller can see, which RLS decides (creator or
    member, ADR-018): `matters` is read under the same anchor, so no other matter can enter."""
    q: dict[str, Any] = {"q": query, "m": matter_id, "n": limit + 1}
    scope = "= :m" if matter_id is not None else "IN (SELECT id FROM matters)"
    hits: list[SearchHit] = []

    def run(sql: str, kind: HitKind, **extra: Any) -> None:
        for r in conn.execute(text(sql), {**q, **extra}).all():
            hits.append(
                SearchHit(
                    kind=kind, title=r.title or "", snippet=r.snippet or "", rank=float(r.rank),
                    cite_id=getattr(r, "cite_id", None),
                    conversation_id=getattr(r, "conversation_id", None),
                    matter_id=r.matter_id,
                    conversation_kind=getattr(r, "conversation_kind", None),
                )
            )  # fmt: skip

    cfg = "CASE c.language WHEN 'en' THEN 'legal_en'::regconfig ELSE 'legal_es'::regconfig END"
    unit = f"ts_headline({cfg}, c.text, x.q, '{_HEADLINE}') AS snippet, ts_rank_cd(c.fts, x.q)"
    x = f"(SELECT {_TSQ} AS q) x"

    def free(col: str) -> tuple[str, str]:
        """(headline, rank) of a free-text column, both languages."""
        tsv = _DOC_TSV.format(col=col)
        head = f"ts_headline('legal_es', {col}, x.q, '{_HEADLINE}') AS snippet"
        return head, f"ts_rank_cd({tsv}, x.q) AS rank FROM"

    # the matter's documents: their units' own full-text column (ADR-025)
    run(
        f"SELECT f.title, c.cite_id, c.matter_id, {unit} AS rank "
        f"FROM chunks c JOIN client_files f ON f.document_id = c.document_id, {x} "
        f"WHERE c.matter_id {scope} AND NOT c.is_navigation AND c.fts @@ x.q "
        "ORDER BY rank DESC, c.cite_id LIMIT :n",
        "document",
    )
    # the law the matter keeps: saved sources and the law side of its links
    run(
        f"SELECT c.citation_string AS title, c.cite_id, k.matter_id, {unit} AS rank FROM chunks c "
        f"JOIN (SELECT cite_id, matter_id FROM matter_sources WHERE matter_id {scope} "
        f"UNION SELECT law_cite_id, matter_id FROM matter_links WHERE matter_id {scope}) k "
        f"ON k.cite_id = c.cite_id, {x} "
        "WHERE c.matter_id IS NULL AND c.fts @@ x.q ORDER BY rank DESC, c.cite_id LIMIT :n",
        "source",
    )
    # notes, link notes and the matter's conversations (questions and delivered answers)
    head, rank = free("n.body")
    run(
        f"SELECT '' AS title, n.matter_id, {head}, {rank} matter_notes n, {x} "
        f"WHERE n.matter_id {scope} "
        f"AND ({_DOC_TSV.format(col='n.body')}) @@ x.q ORDER BY rank DESC LIMIT :n",
        "note",
    )
    head, rank = free("l.note")
    run(
        f"SELECT l.law_cite_id AS cite_id, '' AS title, l.matter_id, {head}, {rank} "
        f"matter_links l, {x} WHERE l.matter_id {scope} AND l.note IS NOT NULL "
        f"AND ({_DOC_TSV.format(col='l.note')}) @@ x.q ORDER BY rank DESC LIMIT :n",
        "link",
    )
    head, rank = free("ms.content")
    run(
        "SELECT cv.title, cv.id AS conversation_id, cv.kind AS conversation_kind, cv.matter_id, "
        f"{head}, {rank} messages ms "
        f"JOIN conversations cv ON cv.id = ms.conversation_id, {x} "
        f"WHERE cv.matter_id {scope} AND (ms.role = 'user' OR ms.status = 'answered') "
        f"AND ({_DOC_TSV.format(col='ms.content')}) @@ x.q ORDER BY rank DESC LIMIT :n",
        "message",
    )
    hits.sort(key=lambda h: (-h.rank, h.kind, h.title, h.cite_id or ""))
    if matter_id is None and hits:  # say which matter each hit belongs to
        rows = conn.execute(
            text("SELECT id, title FROM matters WHERE id = ANY(:ids)"),
            {"ids": list({h.matter_id for h in hits if h.matter_id})},
        ).all()
        names = {r.id: r.title for r in rows}
        hits = [h.model_copy(update={"matter_title": names.get(h.matter_id)}) for h in hits]
    return SearchResult(query=query, hits=hits[:limit], truncated=len(hits) > limit)


@search_router.get("/search", response_model=SearchResult)
def search_all(
    p: PrincipalDep,
    st: StateDep,
    q: str = Query(min_length=2, max_length=200),
) -> SearchResult:
    """ADR-090: every matter the caller can see, in one search."""
    with tenant_transaction(st.engine, p.tenant_id, user_id=p.user_id) as conn:
        return search_matter(conn, None, q.strip(), st.settings.matter_search_max_hits)


@router.get("/{matter_id}/search", response_model=SearchResult)
def search(
    matter_id: uuid.UUID,
    p: PrincipalDep,
    st: StateDep,
    q: str = Query(min_length=2, max_length=200),
) -> SearchResult:
    with tenant_transaction(st.engine, p.tenant_id, user_id=p.user_id) as conn:
        _visible_matter(conn, matter_id)
        return search_matter(conn, matter_id, q.strip(), st.settings.matter_search_max_hits)
