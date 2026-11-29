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
import re
import unicodedata
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, Final, Literal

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
from app.settings import Settings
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
        "old": "texto anterior, versión {v}",
        "new": "texto vigente, versión {v}",
    },
    "en": {
        "del": "removed",
        "ins": "added",
        "none": "(no current text: the provision no longer exists)",
        "change": {"amended": "amended", "derogated": "repealed", "removed": "removed"},
        "old": "previous text, version {v}",
        "new": "current text, version {v}",
    },
}


def label_versions(
    frags: list[Fragment], old_version: str, new_version: str | None, language: str
) -> list[Fragment]:
    """ADR-070: both versions of a law carry the same citation ("Código Penal Federal, art. 424"),
    so a fragment's `cita` is the only place the model reads which text is which; it now says it.
    Only the label changes: ids, texts and what is citable are the same."""
    lab = _LABELS[language]
    out: list[Fragment] = []
    for f in frags:
        v = article_stem(f.cite_id)[1]
        role = (
            str(lab["old"]).format(v=v)
            if v == old_version
            else str(lab["new"]).format(v=v)
            if v == new_version
            else None
        )
        out.append(
            f.model_copy(update={"citation_string": f"{f.citation_string} ({role})"}) if role else f
        )
    return out


# The note is stored in `matter_impact_notes.content`, CHECK (length(content) <= 12000) (migration
# 0021). A longer note is a runaway for this workflow: the validator refuses it (one regeneration,
# then the system's refusal) instead of the insert failing as an internal error (ADR-070).
NOTE_MAX_CHARS = 12_000


def _impact_config(s: Settings) -> ValidationConfig:
    return ValidationConfig.from_settings(s).model_copy(update={"max_answer_chars": NOTE_MAX_CHARS})


EDITORIAL = "retrieval.impact_editorial_only"  # refusal reason key: only DOF notes/format changed

# What the official publication adds around the law's text without being law: reform notes after
# a paragraph ("Párrafo reformado DOF 10-01-1994"), errata and history lines, the header with the
# last reform's date, and the list markers Docling adds before fracciones ("2. IX.- ..."). Measured
# on the CPF reform of 2026-11-13: 25 of the 67 articles the lineage marks "amended" differ only
# in these.
_EDITORIAL = (
    re.compile(
        r"(?:P[aá]rrafo|Fracci[oó]n|Inciso|Art[ií]culo|Apartado|Base|Numeral|Cap[ií]tulo|T[ií]tulo|"
        r"Denominaci[oó]n)(?:\s+\w+){0,3}\s+(?:adicionad[oa]s?|reformad[oa]s?|derogad[oa]s?|"
        r"recorrid[oa]s?)\s+(?:\w+\s+){0,4}DOF\s+\d{2}-\d{2}-\d{4}(?:\s*,\s*\d{2}-\d{2}-\d{4})*",
        re.IGNORECASE,
    ),
    re.compile(r"Fe de erratas[^.]*DOF\s+\d{2}-\d{2}-\d{4}\.?", re.IGNORECASE),
    re.compile(r"(?:Reformad[oa]|Derogad[oa]|Adicionad[oa])\s+DOF\s+[\d\-,\s]+\d", re.IGNORECASE),
    re.compile(r"[ÚU]ltima reforma publicada\s+DOF\s+\d{2}-\d{2}-\d{4}", re.IGNORECASE),
    re.compile(r"[ÚU]ltima reforma\s+DOF\s+\d{2}-\d{2}-\d{4}", re.IGNORECASE),
    re.compile(r"(?<![\w.])\d{1,3}\.\s*(?=(?:[IVXLC]+\s*\.?\s*-|[A-Za-z]\)))"),
    re.compile(r"(?m)^\s*\d{1,3}\.\s+(?=[A-ZÁÉÍÓÚÑ])"),  # "2. Si los errores ..." at a line start
)


def substantive_words(text_: str) -> list[str]:
    """The words of a text once the publication's editorial notes and list markers are removed,
    accent- and case-folded. Two versions with the same words differ only editorially."""
    text_ = re.sub("[\u00ad\u200b\u200c\u200d\ufeff]", "", text_)  # soft hyphens, zero-width
    for rx in _EDITORIAL:
        text_ = rx.sub(" ", text_)
    t = unicodedata.normalize("NFKD", text_)
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.findall(r"\w+", t)


def editorial_only(old: str, new: str) -> bool:
    return substantive_words(old) == substantive_words(new)


MOVED = "retrieval.impact_text_moved"  # refusal reason key: "removed" text sits elsewhere today


def removed_runs(old: str, new: str, min_words: int) -> list[list[str]]:
    """Runs of at least `min_words` substantive words that the new article no longer has."""
    a, b = substantive_words(old), substantive_words(new)
    ops = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    return [
        a[i1:i2]
        for op, i1, i2, _j1, _j2 in ops
        if op in ("delete", "replace") and i2 - i1 >= min_words
    ]


def moved_elsewhere(
    runs: list[list[str]], units: list[tuple[str, str]], own_stem: str, window: int
) -> list[str]:
    """Units of the NEW version, outside the article, that contain a removed run's first `window`
    words in order: the text moved (or was parsed under another article); it was not repealed.
    Measured on the CPF of 2026-11-13: art. 13 fracc. VI-VIII is stored inside art. 12."""
    found: list[str] = []
    probes = [" ".join(r[:window]) for r in runs]
    for cid, txt in units:
        if article_stem(cid)[0] == own_stem:
            continue
        words = " ".join(substantive_words(txt))
        if any(pr and pr in words for pr in probes) and cid not in found:
            found.append(cid)
    return found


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


def article_stem(cite_id: str) -> tuple[str, str]:
    """(stem of the ARTICLE, version) of a cite_id: MX-FED-CPF-ART15-FRACVIII-v2026.11 ->
    (MX-FED-CPF-ART15, 2026.11). Units outside an article (headings, decree lists) keep their own
    stem."""
    base, _, version = cite_id.rpartition("-v")
    parts = base.split("-")
    k = next((i for i, p in enumerate(parts) if p.startswith(("ART", "TRANS"))), None)
    return ("-".join(parts[: k + 1]) if k is not None else base), version


def article_units(conn: Connection, ctx: Any, cite_id: str, embedder: Any, limit: int) -> list[Hit]:
    """Every non-navigation unit of the article `cite_id` belongs to, in THAT version, in document
    order, loaded under the session's predicate (`hits_by_cite`)."""
    stem, version = article_stem(cite_id)
    rx = f"^{re.escape(stem)}(-.*)?-v{re.escape(version)}$"
    ids = list(
        conn.execute(
            text(
                "SELECT c.cite_id FROM chunks c JOIN doc_nodes n ON n.id = c.node_id "
                "AND n.tenant_id = c.tenant_id WHERE c.cite_id ~ :rx AND NOT c.is_navigation "
                "ORDER BY n.ordinal, c.cite_id LIMIT :n"
            ),
            {"rx": rx, "n": limit},
        ).scalars()
    )
    if cite_id not in ids:
        ids.insert(0, cite_id)
    return hits_by_cite(conn, ctx, list(dict.fromkeys(ids)), embedder)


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
    old_units: list[Hit] = []
    new_units: list[Hit] = []
    if jid is not None:
        ctx = load_session_context(conn, tenant_id, jid, language=language, include_historical=True)
        # the WHOLE article of each version: unit boundaries can move between two parses of the
        # same law, so a unit alone may look shortened when its text only moved to a sibling unit
        old_units = article_units(conn, ctx, cite_id, deps.embedder, s.impact_max_units)
        if succ.current:
            new_units = article_units(conn, ctx, succ.current, deps.embedder, s.impact_max_units)
        seen: set[str] = set()
        for h in (*old_units, *new_units):
            if h.cite_id not in seen:
                seen.add(h.cite_id)
                hits.append(h.model_copy(update={"rank": len(hits) + 1, "score": 1.0}))
    old = next((h for h in hits if h.cite_id == cite_id), None)
    new = next((h for h in hits if h.cite_id == succ.current), None) if succ.current else None
    old_art = "\n".join(h.text for h in old_units)
    new_art = "\n".join(h.text for h in new_units) if new is not None else None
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
    reason: str | None = None
    if old is None or not frags or ctx is None:  # the cited text cannot be shown: no model call
        reason = NO_TEXT
    elif new_art is not None and editorial_only(old_art, new_art):
        # only the publication's notes or format changed: the system says so itself
        reason = EDITORIAL
    elif new is not None and new_art is not None:
        # text that left the article and sits in another unit of the NEW version, or that entered
        # it from another unit of the OLD version, moved (or was parsed under another article)
        n_min = s.impact_moved_min_words
        checks = (
            (removed_runs(old_art, new_art, n_min), new.document_id, article_stem(new.cite_id)[0]),
            (removed_runs(new_art, old_art, n_min), old.document_id, article_stem(cite_id)[0]),
        )
        moved: list[str] = []
        for runs, doc_id, stem in checks:
            if not runs:
                continue
            units = [
                (r.cite_id, r.text)
                for r in conn.execute(
                    text(
                        "SELECT cite_id, text FROM chunks WHERE document_id = :d "
                        "AND NOT is_navigation"
                    ),
                    {"d": doc_id},
                )
            ]
            moved += [m for m in moved_elsewhere(runs, units, stem, n_min) if m not in moved]
        if moved:
            filters["moved_to"] = moved[:10]
            reason = MOVED
    if reason is not None or old is None or ctx is None:
        reason = reason or NO_TEXT
        block = refusal_block(reason)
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
                "refusal_reason": reason,
                "model_profile": deps.model_profile,
                "workflow": WORKFLOW,
            },
        )
        return ImpactResult(
            rid, "refused", None, reason, (), cite_id, succ.current, succ.change, succ.published_on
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
            # which fragments are which, by VERSION, never by bare id: a bare id in the user turn is
            # copied back without its `[cite: ]` marker (measured 2026-11-28, 4 of 5 notes refused)
            f"El texto anterior es la versión {article_stem(cite_id)[1]}; "
            + (
                f"el texto vigente, la versión {article_stem(succ.current)[1]}."
                if succ.current
                else "no hay texto vigente."
            ),
            "Comparación palabra por palabra calculada por el sistema (no es fuente):",
            word_diff(old_art, new_art, language, s.impact_diff_chars),
        ]
    )
    alias = WORKFLOW_ALIAS[WORKFLOW]
    session = SessionPrompt(
        workflow=WORKFLOW,
        persona="general",
        language=_PROMPT_LANG[language],  # type: ignore[arg-type]
        jurisdiction_display=jurisdiction_display(conn, ctx),
    )
    if deps.settings.impact_version_labels:  # ADR-070, measured against the plain labels
        frags = label_versions(
            list(frags),
            article_stem(cite_id)[1],
            article_stem(succ.current)[1] if succ.current else None,
            language,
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
        config=_impact_config(s),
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
            validator_config=_impact_config(s).model_dump(),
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
