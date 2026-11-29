"""Reform-impact note of a matter (ADR-059): what changed in a unit the matter cited, verified.

Order (the same contract as `answer_query`):

1. Only a member gets here (RLS, user anchor). The unit must be one the matter itself cited (a saved
   source, or a citation in one of its conversations), and the reform lineage (ADR-017) must say a
   reform amended, repealed or removed it. Anything else is refused before any retrieval.
2. Sources: the version the matter cited and, if it still exists, where it leads today, both loaded
   under the jurisdiction of the cited law with history on (the old version is not current). Nothing
   is searched. If the old text cannot be shown, the system refuses before any model call (ADR-005).
3. Material in the USER turn only: the matter's title and description (clipped), the citation, the
   change and its date, and a word-by-word comparison COMPUTED BY CODE (labelled as not a source).
4. The workflow prompt `impacto` is composed like any other; the validator checks every citation,
   quotation and coverage; what to review in the matter is `[razonamiento estratégico]`; one
   regeneration, then a system-written refusal (ADR-007). Audit row and trace as for an answer.

v1 runs on demand from an alert, never unattended: no cross-tenant job and no model call nobody
asked for (a deviation from ADR-059 B, recorded there).
"""

from __future__ import annotations

import difflib
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Final, Literal

from sqlalchemy import Connection, text

from app.chat.service import WORKFLOW_ALIAS, ChatDeps, Citation, jurisdiction_display
from app.corpus.lineage import successions
from app.ingestion.chunker import CHUNKER_VERSION
from app.observability.trace import TracedAttempt, TraceRecord
from app.prompts.composer import SessionPrompt
from app.rag.context import load_session_context
from app.rag.expansion import build_context, render_context
from app.rag.gate import refusal_block
from app.rag.search import hits_by_cite
from app.rag.types import Fragment, Hit
from app.validation.audit import write_audit
from app.validation.loop import generate_validated
from app.validation.types import RetrievedSet, ValidationConfig

WORKFLOW: Final = "impacto"
NO_TEXT = "retrieval.impact_no_text"  # refusal reason key: the cited version cannot be shown
CHANGES = ("amended", "derogated", "removed")
_PROMPT_LANG = {"es": "es-MX", "en": "en-US"}
_LABELS = {
    "es": {
        "del": "suprimido",
        "ins": "agregado",
        "none": "(sin texto vigente: la disposición ya no existe)",
        "change": {"amended": "reformada", "derogated": "derogada", "removed": "eliminada"},
    },
    "en": {
        "del": "removed",
        "ins": "added",
        "none": "(no current text: the provision no longer exists)",
        "change": {"amended": "amended", "derogated": "repealed", "removed": "removed"},
    },
}


class ImpactError(LookupError):
    """A request the system will not run: `code` is a key the API maps to 404/422."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ImpactResult:
    request_id: uuid.UUID
    status: Literal["answered", "refused"]
    content: str | None
    refusal_reason: str | None
    citations: tuple[Citation, ...]
    cite_id: str
    current_cite_id: str | None
    change: str
    published_on: date | None


def word_diff(old: str, new: str | None, language: str, limit: int) -> str:
    """Code's comparison of the two texts, word by word (never a model's)."""
    lab = _LABELS[language]
    if new is None:
        return str(lab["none"])
    a, b = old.split(), new.split()
    lines: list[str] = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op in ("delete", "replace"):
            lines.append(f"- {lab['del']}: «{' '.join(a[i1:i2])}»")
        if op in ("insert", "replace"):
            lines.append(f"+ {lab['ins']}: «{' '.join(b[j1:j2])}»")
    out = "\n".join(lines) or "="
    return out if len(out) <= limit else out[:limit].rsplit("\n", 1)[0] + "\n…"


def cited_by_matter(conn: Connection, matter_id: uuid.UUID, cite_id: str) -> bool:
    return (
        conn.execute(
            text(
                "SELECT 1 FROM matter_sources WHERE matter_id = :m AND cite_id = :c "
                "UNION ALL SELECT 1 FROM messages x "
                "JOIN conversations c ON c.id = x.conversation_id "
                "WHERE c.matter_id = :m AND x.citations @> CAST(:j AS jsonb) LIMIT 1"
            ),
            {"m": matter_id, "c": cite_id, "j": f'[{{"cite_id": "{_json_str(cite_id)}"}}]'},
        ).first()
        is not None
    )


def _json_str(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def _retrieved(frags: list[Fragment], hits: list[Hit]) -> RetrievedSet:
    shown = {cid for f in frags for cid in (f.cite_id, *f.also_cite_ids)}
    entries: list[tuple[str, list[str]]] = [
        (h.cite_id, [h.text]) for h in hits if h.cite_id in shown
    ]
    for f in frags:
        entries.extend((cid, [f.text]) for cid in (f.cite_id, *f.also_cite_ids))
    return RetrievedSet.build(entries)


def build_impact_note(
    conn: Connection,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    matter_id: uuid.UUID,
    cite_id: str,
    language: Literal["es", "en"],
    deps: ChatDeps,
    on_stage: Callable[[str], None] | None = None,
) -> ImpactResult:
    """`conn` is inside `tenant_transaction(tenant_id, user_id=...)`."""
    if conn.execute(text("SELECT app_tenant_id()")).scalar_one() != tenant_id:
        raise RuntimeError("connection anchored on another tenant")
    stage = on_stage or (lambda _n: None)
    s = deps.settings
    matter = conn.execute(
        text("SELECT title, description FROM matters WHERE id = :m"), {"m": matter_id}
    ).one_or_none()
    if matter is None:
        raise ImpactError("not_found")
    if not cited_by_matter(conn, matter_id, cite_id):
        raise ImpactError("impact_not_cited")
    succ = successions(conn, [cite_id]).get(cite_id)
    if succ is None or succ.change not in CHANGES:
        raise ImpactError("impact_no_reform")
    stage("collecting")
    jid = conn.execute(
        text("SELECT jurisdiction_id FROM chunks WHERE cite_id = :c LIMIT 1"), {"c": cite_id}
    ).scalar_one_or_none()
    hits: list[Hit] = []
    ctx = None
    if jid is not None:
        ctx = load_session_context(conn, tenant_id, jid, language=language, include_historical=True)
        ids = [cite_id, *([succ.current] if succ.current and succ.current != cite_id else [])]
        hits = [
            h.model_copy(update={"rank": i, "score": 1.0})
            for i, h in enumerate(hits_by_cite(conn, ctx, ids, deps.embedder), 1)
        ]
    old = next((h for h in hits if h.cite_id == cite_id), None)
    new = next((h for h in hits if h.cite_id == succ.current), None) if succ.current else None
    frags = (
        build_context(
            conn,
            hits,
            budget_tokens=s.retrieval_context_budget_tokens,
            counter=deps.counter,
            citable_units=s.context_citable_units,
            include_historical=True,
            apartado=s.context_unit_apartado,
        )
        if old is not None
        else []
    )
    query = f"[nota de impacto] matter={matter_id} cite={cite_id}"
    filters: dict[str, object] = {
        "matter_id": str(matter_id),
        "workflow": WORKFLOW,
        "cite_id": cite_id,
        "change": succ.change,
    }
    hit_ids = [h.cite_id for h in hits]
    if old is None or not frags or ctx is None:  # the cited text cannot be shown: no model call
        block = refusal_block(NO_TEXT)
        rid = write_audit(
            conn,
            tenant_id=tenant_id,
            query_text=query,
            filters=filters,
            retrieved_cite_ids=hit_ids,
            result=None,
            output_text=block,
            event_type="refusal",
            user_id=user_id,
            extra_verdict={
                "refusal_reason": NO_TEXT,
                "model_profile": deps.model_profile,
                "workflow": WORKFLOW,
            },
        )
        return ImpactResult(
            rid, "refused", None, NO_TEXT, (), cite_id, succ.current, succ.change, succ.published_on
        )

    stage("generating")
    lab = _LABELS[language]
    desc = (matter.description or "")[: s.impact_material_chars]
    user = "\n".join(
        [
            f"Asunto: {matter.title}",
            f"Descripción del asunto: {desc}"
            if desc
            else "Descripción del asunto: (sin descripción)",
            f"Disposición citada por el asunto: {succ.citation_string} ({cite_id})",
            f"Cambio registrado: {lab['change'][succ.change]}"  # type: ignore[index]
            + (
                f" · reforma publicada el {succ.published_on.isoformat()}"
                if succ.published_on
                else ""
            ),
            f"Texto vigente: {succ.current or '(ninguno)'}",
            "Comparación palabra por palabra calculada por el sistema (no es fuente):",
            word_diff(old.text, new.text if new else None, language, s.impact_diff_chars),
        ]
    )
    alias = WORKFLOW_ALIAS[WORKFLOW]
    session = SessionPrompt(
        workflow=WORKFLOW,
        persona="general",
        language=_PROMPT_LANG[language],  # type: ignore[arg-type]
        jurisdiction_display=jurisdiction_display(conn, ctx),
    )
    context = render_context(frags)
    prompt = deps.composer.compose(session, context)
    spec = (
        deps.aliases.require_pinned(alias)
        if deps.require_pinned_models
        else deps.aliases.spec(alias)
    )
    retrieved = _retrieved(frags, hits)
    result = generate_validated(
        deps.llm,
        alias,
        system=prompt.system,
        user=user,
        retrieved=retrieved,
        workflow=WORKFLOW,
        tenant_id=str(tenant_id),
        max_tokens=spec.max_answer_tokens,
        regen_max_tokens=s.validator_regen_max_tokens,
        config=ValidationConfig.from_settings(s),
    )
    answered = result.answer is not None
    reason = None if answered else (result.refusal.reason_key if result.refusal else "refused")
    output = result.answer if answered else (result.refusal.block if result.refusal else None)
    rid = write_audit(
        conn,
        tenant_id=tenant_id,
        query_text=query,
        filters=filters,
        retrieved_cite_ids=hit_ids,
        result=result,
        output_text=output,
        event_type="query" if answered else "refusal",
        model_alias=alias,
        user_id=user_id,
        extra_verdict={"model_profile": deps.model_profile, "workflow": WORKFLOW},
    )
    deps.tracer.record(
        TraceRecord(
            request_id=rid,
            tenant_id=tenant_id,
            occurred_at=datetime.now(UTC),
            query=query,
            session={
                "language": language,
                "prompt_language": _PROMPT_LANG[language],
                "persona": "general",
                "workflow": WORKFLOW,
                "model_profile": deps.model_profile,
            },
            filters_sql="",
            filters_params=dict(filters),
            semantic_ids=(),
            lexical_ids=(),
            hits=(),
            retrieved_texts=dict(retrieved.texts),
            gate={},
            jurisdiction_display=session.jurisdiction_display,
            prompt_versions=prompt.versions,
            prompt_sha256=prompt.sha256,
            prompt_system=prompt.system,
            context=context,
            attempts=tuple(
                TracedAttempt(
                    user=a.user,
                    output=a.output,
                    alias=a.alias,
                    resolved_model_id=a.resolved_model_id,
                    verdict=v,
                )
                for a, v in zip(result.attempts, result.verdicts, strict=True)
            ),
            outcome="answered" if answered else "refused",
            answer=result.answer,
            refusal_block=result.refusal.block if result.refusal else None,
            refusal_reason=reason,
            versions={
                "embedding_model": deps.embedder.model,
                "embedding_revision": deps.embedder.revision,
                "chunker_version": CHUNKER_VERSION,
                **{f"alias:{a}": m for a, m in deps.aliases.pinned_ids().items()},
            },
            validator_config=ValidationConfig.from_settings(s).model_dump(),
        )
    )
    citations: tuple[Citation, ...] = ()
    if answered:
        names = {cid: n for f in frags for cid, n in f.unit_names}
        names.update({h.cite_id: h.citation_string for h in hits})
        names.update({f.cite_id: f.citation_string for f in frags})
        citations = tuple(
            Citation(cite_id=c, citation_string=names[c])
            for c in result.verdicts[-1].cited
            if c in names
        )
    return ImpactResult(
        rid,
        "answered" if answered else "refused",
        result.answer,
        reason,
        citations,
        cite_id,
        succ.current,
        succ.change,
        succ.published_on,
    )
