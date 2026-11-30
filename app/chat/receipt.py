"""ADR-081: the verification receipt of a delivered answer ("constancia de verificación").

What the market sells as "hallucination-free" is a claim; this module makes ours a record that
anyone in the firm can open later. For one assistant message it reports, separately:

* recorded: what the system checked when it answered (the audit row of that request: attempts,
  regenerations, the final verdict, the resolved model);
* re-checked now, by code: every citation still resolves to a stored unit (cite_ids are immutable,
  invariant 3), and every quotation of at least `validator_quote_min_words` words appears verbatim
  (folded) in the WHOLE article (or transitorio) of a unit cited in the same sentence. The article
  contains the fragment the validator checked when it answered (an apartado or the article itself),
  so a delivered answer cannot fail this by construction; a failure means the stored text changed,
  which invariant 3 forbids, and is reported, never hidden;
* status today of each cited unit: its version and validity, and, when it is no longer current,
  what the reform lineage says happened to it (amended, repealed, removed) and where it leads;
* NOT verified by code, said every time: that a paraphrase is faithful to its source, that the
  cited law applies to the facts, and that nothing relevant is missing (rag.md: provenance, not
  faithfulness).

Read-only. Nothing is generated; no model is called.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, computed_field
from sqlalchemy import Connection, text

from app.corpus.lineage import successions
from app.validation.validator import (
    _ELLIPSIS,
    _fold_cached,
    _quote_spans,
    _units,
    fold_words,
    parse_citations,
)

NOT_VERIFIED: tuple[str, ...] = ("faithfulness", "applicability", "completeness")


class ReceiptUnit(BaseModel):
    model_config = ConfigDict(frozen=True)

    cite_id: str
    citation_string: str | None  # None: the unit no longer exists (a deleted firm document)
    version_label: str | None
    valid_from: date | None
    valid_to: date | None
    current: bool
    change: Literal["amended", "derogated", "removed"] | None = None
    successor: str | None = None
    successor_citation: str | None = None
    changed_on: date | None = None


class ReceiptQuote(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str  # clipped to 140 characters
    cite_ids: tuple[str, ...]
    verified: bool


class Receipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    request_id: uuid.UUID
    status: Literal["answered", "refused"]
    answered_at: datetime
    checked_at: datetime
    # recorded when it answered
    model_id: str | None
    attempts: int
    regenerations: int
    retrieved: int
    grounded: bool | None
    refusal_reason: str | None
    # re-checked now
    citations: int
    citations_resolved: int
    sentences: int
    quotes: tuple[ReceiptQuote, ...]
    units: tuple[ReceiptUnit, ...]
    not_verified: tuple[str, ...] = NOT_VERIFIED

    @computed_field  # type: ignore[prop-decorator]
    @property
    def quotes_verified(self) -> int:
        return sum(q.verified for q in self.quotes)


def _article_texts(conn: Connection, cite_ids: list[str]) -> dict[str, list[str]]:
    """The unit's own text plus the full text of its nearest article/transitorio ancestor (or of
    its own node), read under the caller's RLS and the active generation."""
    if not cite_ids:
        return {}
    rows = conn.execute(
        text(
            "SELECT c.cite_id, c.text, n.full_text AS node_text, "
            "(SELECT a.full_text FROM doc_nodes a WHERE a.document_id = n.document_id "
            " AND a.tenant_id = n.tenant_id AND a.path @> n.path "
            " AND a.node_type IN ('articulo', 'transitorio') "
            " ORDER BY nlevel(a.path) DESC LIMIT 1) AS article_text "
            "FROM chunks c JOIN doc_nodes n ON n.id = c.node_id AND n.tenant_id = c.tenant_id "
            "WHERE c.cite_id = ANY(:ids)"
        ),
        {"ids": cite_ids},
    ).all()
    out: dict[str, list[str]] = {}
    for r in rows:
        out.setdefault(r.cite_id, []).extend(t for t in (r.text, r.node_text, r.article_text) if t)
    return out


def check_quotes(
    answer: str, texts: dict[str, list[str]], min_words: int
) -> tuple[list[ReceiptQuote], int]:
    """Each quotation segment of >= `min_words` words, against the articles of the units cited in
    its own sentence (the validator's rule, with the article as the source). Returns the quotes and
    the number of sentence units read."""
    units = _units(answer)
    quotes: list[ReceiptQuote] = []
    for unit in units:
        spans = _quote_spans(unit)
        if not spans:
            continue
        ids = tuple(dict.fromkeys(parse_citations(unit)))
        allowed = [_fold_cached(t) for c in ids for t in texts.get(c, ())]
        for s, e in spans:
            for seg in _ELLIPSIS.split(unit[s + 1 : e - 1]):
                seg_f = fold_words(seg).strip(" .,;:")
                if len(seg_f.split()) < min_words:
                    continue
                quotes.append(
                    ReceiptQuote(
                        text=seg.strip()[:140],
                        cite_ids=ids,
                        verified=any(seg_f in a for a in allowed),
                    )
                )
    return quotes, len(units)


def _units_today(conn: Connection, cite_ids: list[str]) -> list[ReceiptUnit]:
    rows = {
        r.cite_id: r
        for r in conn.execute(
            text(
                "SELECT c.cite_id, c.citation_string, c.is_current, d.version_label, d.valid_from, "
                "d.valid_to FROM chunks c JOIN documents d ON d.id = c.document_id "
                "AND d.tenant_id = c.tenant_id WHERE c.cite_id = ANY(:ids)"
            ),
            {"ids": cite_ids},
        ).all()
    }
    gone = [c for c in cite_ids if c not in rows or not rows[c].is_current]
    succ = successions(conn, gone)
    out: list[ReceiptUnit] = []
    for c in cite_ids:
        r = rows.get(c)
        s = succ.get(c)
        change = s.change if s is not None and s.change != "unchanged" else None
        if r is None:
            out.append(ReceiptUnit(cite_id=c, citation_string=None, version_label=None,
                                   valid_from=None, valid_to=None, current=False,
                                   change="removed"))  # fmt: skip
            continue
        out.append(
            ReceiptUnit(
                cite_id=c,
                citation_string=r.citation_string,
                version_label=r.version_label,
                valid_from=r.valid_from,
                valid_to=r.valid_to,
                current=bool(r.is_current),
                change=change if change in ("amended", "derogated", "removed") else None,
                successor=s.current if s is not None and s.current != c else None,
                successor_citation=s.citation_string if s is not None else None,
                changed_on=s.published_on if s is not None else None,
            )
        )
    return out


def build_receipt(
    conn: Connection, conv_id: uuid.UUID, request_id: uuid.UUID, *, min_words: int
) -> Receipt | None:
    """`conn` must be inside `tenant_transaction(..., user_id=...)`: the message is read under the
    `message` policy, so a caller who cannot see the conversation gets None (404)."""
    msg = conn.execute(
        text(
            "SELECT content, status, refusal_reason, citations, created_at FROM messages "
            "WHERE conversation_id = :c AND request_id = :r AND role = 'assistant' LIMIT 1"
        ),
        {"c": conv_id, "r": request_id},
    ).one_or_none()
    if msg is None:
        return None
    audit = conn.execute(
        text(
            "SELECT verdict, regenerations, retrieved_cite_ids, resolved_model_id FROM audit_log "
            "WHERE request_id = :r ORDER BY id DESC LIMIT 1"
        ),
        {"r": request_id},
    ).one_or_none()
    verdict: dict[str, Any] = (audit.verdict if audit is not None else None) or {}
    answer = (msg.content or "") if msg.status == "answered" else ""
    stored = [c["cite_id"] for c in (msg.citations or []) if isinstance(c, dict) and "cite_id" in c]
    cited = list(dict.fromkeys(stored + parse_citations(answer)))
    texts = _article_texts(conn, cited)
    quotes, sentences = check_quotes(answer, texts, min_words)
    return Receipt(
        request_id=request_id,
        status="answered" if msg.status == "answered" else "refused",
        answered_at=msg.created_at,
        checked_at=conn.execute(text("SELECT now()")).scalar_one(),
        model_id=audit.resolved_model_id if audit is not None else None,
        attempts=len(verdict.get("attempts") or []),
        regenerations=int(audit.regenerations or 0) if audit is not None else 0,
        retrieved=len(audit.retrieved_cite_ids or []) if audit is not None else 0,
        grounded=verdict.get("grounded"),
        refusal_reason=msg.refusal_reason,
        citations=len(cited),
        citations_resolved=sum(c in texts for c in cited),
        sentences=sentences,
        quotes=tuple(quotes),
        units=tuple(_units_today(conn, cited)),
    )
