"""Query path: predicate -> arms -> RRF -> rerank -> tau gate -> parent expansion (architecture.md
data flow). Stops at the gate: a refusal short-circuits BEFORE any LLM call."""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Connection

from app.ingestion.tokens import TokenCounter
from app.rag.context import SessionContext
from app.rag.crossref import referenced_stems
from app.rag.expansion import build_context
from app.rag.fusion import convex, rrf
from app.rag.gate import apply_gate, refusal_block
from app.rag.search import QueryEmbedder, hits_by_cite, hits_by_stem, lexical_arm, semantic_arm
from app.rag.types import Fragment, Hit, Refusal
from app.settings import Settings


class Reranker(Protocol):
    name: str

    def score(self, query: str, texts: list[str]) -> list[float]: ...


class SubSearch(BaseModel):
    """ADR-056: what one planner sub-question found. `ids`: its best hits that clear tau (the issue
    is supported by any of them); `added`: those not already in the question's own hits."""

    model_config = ConfigDict(frozen=True)

    query: str
    ids: tuple[str, ...]
    added: tuple[str, ...]
    best_score: float | None


class Retrieval(BaseModel):
    model_config = ConfigDict(frozen=True)

    refusal: Refusal | None
    hits: tuple[Hit, ...]  # reranked, best first; only those rendered into `fragments` are citable
    fragments: tuple[Fragment, ...]
    semantic_ids: tuple[str, ...]
    lexical_ids: tuple[str, ...]
    extra: tuple[SubSearch, ...] = ()  # ADR-056, in the planner's order


def explicit_units(
    conn: Connection, ctx: SessionContext, query: str, embedder: QueryEmbedder, settings: Settings
) -> list[Hit]:
    """Only references whose law is NAMED in the query (never inferred from context, never an
    ambiguous or unloaded law) are resolved."""
    from app.corpus.verify import extract, stem

    stems = [s for r in extract(query) if r.resolution == "named" and (s := stem(r))]
    if not stems:
        return []
    limit = min(settings.retrieval_explicit_max, settings.retrieval_rerank_top)
    return hits_by_stem(conn, ctx, list(dict.fromkeys(stems)), embedder, limit=limit)


def _rank(
    conn: Connection,
    ctx: SessionContext,
    query: str,
    *,
    embedder: QueryEmbedder,
    reranker: Reranker,
    settings: Settings,
    explicit: bool,
) -> tuple[list[Hit], list[Hit], list[Hit], list[Hit]]:
    """Arms -> fusion -> (explicit pins) -> rerank. Returns (top, pinned, semantic, lexical)."""
    sem = semantic_arm(conn, ctx, query, embedder, top=settings.retrieval_arm_top)
    lex = lexical_arm(
        conn, ctx, query, top=settings.retrieval_arm_top, match=settings.lexical_match
    )
    if settings.retrieval_arms == "semantic":  # per-arm baseline runs (rag.md)
        lex = []
    elif settings.retrieval_arms == "lexical":
        sem = []
    by_cite = {h.cite_id: h for h in (*lex, *sem)}
    if settings.retrieval_fusion == "convex":  # ADR-048, measured against RRF
        a = settings.retrieval_convex_alpha
        fused = convex(
            [[(h.cite_id, h.score) for h in sem], [(h.cite_id, h.score) for h in lex]],
            weights=(a, 1.0 - a),
            top=settings.retrieval_rrf_top,
        )
    else:
        fused = rrf(
            [[h.cite_id for h in sem], [h.cite_id for h in lex]],
            k=settings.retrieval_rrf_k,
            top=settings.retrieval_rrf_top,
        )
    cands = [by_cite[c] for c, _ in fused]
    # ADR-022: units the query names explicitly (resolved by the citation grammar, under the same
    # predicate) are candidates too, and go first whatever their similarity score
    pinned = (
        explicit_units(conn, ctx, query, embedder, settings)
        if explicit and settings.retrieval_explicit_reference
        else []
    )
    pinned_ids = [h.cite_id for h in pinned]
    cands = [*pinned, *[h for h in cands if h.cite_id not in set(pinned_ids)]]
    # rerank_breadcrumb: score what was embedded (breadcrumb + text), not the bare text
    texts = [f"{h.breadcrumb}\n{h.text}" if settings.rerank_breadcrumb else h.text for h in cands]
    scores = reranker.score(query, texts) if cands else []
    if len(scores) != len(cands):
        raise RuntimeError("reranker returned a different number of scores than candidates")
    first = {c: i for i, c in enumerate(pinned_ids)}
    if settings.retrieval_rerank_order:
        order = sorted(
            zip(cands, scores, strict=True),
            key=lambda p: (first.get(p[0].cite_id, len(first)), -p[1], p[0].cite_id),
        )
    else:  # baseline: pins first, then the fused order as it came (already deterministic)
        order = list(zip(cands, scores, strict=True))
    if (
        settings.retrieval_local_first
        and ctx.country in ("MX", "US")  # ADR-095: US state sessions too
        and ctx.level in ("state", "municipal")
    ):
        k = len([p for p in order if p[0].cite_id in first])
        order = [*order[:k], *local_first(order[k:], settings.refusal_tau)]
    top = [
        h.model_copy(update={"score": float(s), "rank": i})
        for i, (h, s) in enumerate(order[: settings.retrieval_rerank_top], 1)
    ]
    return top, pinned, sem, lex


def local_first(order: list[tuple[Hit, float]], tau: float | None) -> list[tuple[Hit, float]]:
    """ADR-054 B: in a Mexican state or municipal session, the session's own law that clears tau
    goes just ahead of the first federal-matters-only unit (CCF, CPF); nothing else moves and no
    federal unit is dropped. CCF art. 1o limits that code to federal matters: in a civil or
    criminal question of the common order the state's own code governs."""
    from app.corpus.regimes import FEDERAL_SCOPE_CODES

    def local(h: Hit) -> bool:  # the session's own state or municipal law, in either country
        parts = h.cite_id.split("-")
        return parts[0] in ("MX", "US") and len(parts) > 1 and parts[1] != "FED"

    lifted = [p for p in order if local(p[0]) and tau is not None and p[1] >= tau]
    out: list[tuple[Hit, float]] = []
    done: set[str] = set()
    for h, sc in order:
        if h.cite_id.startswith(FEDERAL_SCOPE_CODES):
            for q in lifted:
                if q[0].cite_id not in done:
                    out.append(q)
                    done.add(q[0].cite_id)
        if h.cite_id not in done:
            out.append((h, sc))
            done.add(h.cite_id)
    return out


def _sub_searches(
    conn: Connection,
    ctx: SessionContext,
    queries: tuple[str, ...],
    have: set[str],
    *,
    embedder: QueryEmbedder,
    reranker: Reranker,
    settings: Settings,
) -> list[tuple[SubSearch, list[Hit]]]:
    """ADR-056 / ADR-009: each sub-question is searched under the SAME predicate, never with
    explicit pins (a sub-question is model text), and may only add its best hits that clear tau."""
    tau = settings.refusal_tau
    out: list[tuple[SubSearch, list[Hit]]] = []
    for q in queries:
        ranked, _, _, _ = _rank(conn, ctx, q, embedder=embedder, reranker=reranker,
                                settings=settings, explicit=False)  # fmt: skip
        good = [h for h in ranked if tau is not None and h.score >= tau]
        good = good[: settings.planner_hits_per_subquery]
        new = [h for h in good if h.cite_id not in have]
        have.update(h.cite_id for h in new)
        best = max((h.score for h in ranked), default=None)
        sub = SubSearch(query=q, ids=tuple(h.cite_id for h in good),
                        added=tuple(h.cite_id for h in new), best_score=best)  # fmt: skip
        out.append((sub, new))
    return out


def retrieve(
    conn: Connection,
    ctx: SessionContext,
    query: str,
    *,
    embedder: QueryEmbedder,
    reranker: Reranker,
    counter: TokenCounter,
    settings: Settings,
    carry: tuple[str, ...] = (),
    extra_queries: tuple[str, ...] = (),
) -> Retrieval:
    """`carry`: ids cited earlier in the same conversation (ADR-016). They never take a slot from
    this query's own hits and never count for the tau gate; they only fill the budget left over.
    `extra_queries` (ADR-056): planner sub-questions, searched only once the question itself passed
    the gate; their hits go after the question's own and before the carried ones."""
    top, pinned, sem, lex = _rank(conn, ctx, query, embedder=embedder, reranker=reranker,
                                  settings=settings, explicit=True)  # fmt: skip
    # ADR-022: a named unit that exists in scope is evidence enough for the gate; the validator
    # still checks every citation and quotation of the answer
    refusal = (
        None
        if pinned
        else apply_gate(top, tau=settings.refusal_tau, min_fragments=settings.refusal_min_fragments)
    )
    if refusal is not None and ctx.as_of is not None and refusal.reason_key == "retrieval.no_hits":
        # ADR-050: nothing in scope is dated to cover that day; say so instead of "no sources"
        refusal = refusal.model_copy(
            update={
                "reason_key": "retrieval.no_version_as_of",
                "block": refusal_block("retrieval.no_version_as_of"),
            }
        )
    sem_ids = tuple(h.cite_id for h in sem)
    lex_ids = tuple(h.cite_id for h in lex)
    if refusal is not None:
        return Retrieval(
            refusal=refusal, hits=tuple(top), fragments=(),
            semantic_ids=sem_ids, lexical_ids=lex_ids,
        )  # fmt: skip
    have = {h.cite_id for h in top}
    extra: list[SubSearch] = []
    if extra_queries:
        found = _sub_searches(conn, ctx, extra_queries, have, embedder=embedder,
                              reranker=reranker, settings=settings)  # fmt: skip
        added = [h for _, new in found for h in new]
        top = [*top, *(h.model_copy(update={"rank": len(top) + i}) for i, h in enumerate(added, 1))]
        extra = [sub for sub, _ in found]
    wanted = [c for c in carry if c not in have][: settings.conversation_carry_max]
    carried = [
        h.model_copy(update={"rank": len(top) + i})
        for i, h in enumerate(hits_by_cite(conn, ctx, wanted, embedder), 1)
    ]
    top = [*top, *carried]
    # ADR-037 (C): units the hits refer to, LAST: only the budget left over, and they are not hits
    xref: list[Hit] = []
    if settings.retrieval_crossref:
        stems = referenced_stems(top, limit=settings.retrieval_crossref_max)
        seen = {h.cite_id for h in top}
        xref = [
            h.model_copy(update={"rank": len(top) + i})
            for i, h in enumerate(
                (
                    x
                    for x in hits_by_stem(
                        conn, ctx, stems, embedder, limit=settings.retrieval_crossref_max_units
                    )
                    if x.cite_id not in seen
                ),
                1,
            )
        ]
    frags = build_context(
        conn, [*top, *xref], budget_tokens=settings.retrieval_context_budget_tokens,
        counter=counter,
        citable_units=settings.context_citable_units, include_historical=ctx.include_historical,
        apartado=settings.context_unit_apartado,
    )  # fmt: skip
    return Retrieval(
        refusal=None, hits=tuple(top), fragments=tuple(frags),
        semantic_ids=sem_ids, lexical_ids=lex_ids, extra=tuple(extra),
    )  # fmt: skip
