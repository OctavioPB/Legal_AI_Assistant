"""ADR-056: a planner role splits a multi-issue question into sub-questions that only ADD searches.

The role is bounded (ADR-055): the utility model, a pinned `utility/planner` prompt with no user
text in it, a closed JSON schema, a token cap; its output is cleaned by code (count, length,
duplicates of the question and of each other). The sub-questions are TEXT for the search arms only:
they run under the SAME SessionContext as the question (scope never comes from text), the question's
own hits keep their ranks and alone decide the tau gate, and the answer is still one direct
generation over the context (ADR-008). Any failure of the planner (model down, bad JSON) means no
sub-questions, never a failed answer: the question is then searched as written.
"""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict

from app.settings import Settings

PLANNER_ALIAS = "cheap-utility"
PLANNER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"issues": {"type": "array", "items": {"type": "string"}}},
    "required": ["issues"],
    "additionalProperties": False,
}


class _Client(Protocol):
    def complete(self, alias: Any, **kwargs: Any) -> Any: ...


class _Composer(Protocol):
    def utility(self, name: Any) -> tuple[str, str]: ...


class Plan(BaseModel):
    model_config = ConfigDict(frozen=True)

    subqueries: tuple[str, ...] = ()
    prompt_version: str | None = None
    resolved_model_id: str | None = None
    raw: str | None = None  # the model's output, for the trace
    error: str | None = None  # why there are no sub-questions, when the planner failed


def _fold(t: str) -> str:
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"[^\w]+", " ", t).strip()


def clean(issues: object, query: str, settings: Settings) -> tuple[str, ...]:
    """Code decides what a sub-question may be. Fewer than two distinct issues = the question is
    one issue, and it is already searched as written."""
    if not isinstance(issues, list):
        return ()
    seen = {_fold(query)}
    out: list[str] = []
    for item in issues:
        if not isinstance(item, str):
            continue
        q = " ".join(item.split())
        key = _fold(q)
        if not key or key in seen or len(q.split()) > settings.planner_max_words:
            continue
        seen.add(key)
        out.append(q)
        if len(out) == settings.planner_max_subqueries:
            break
    return tuple(out) if len(out) >= 2 else ()


def plan(
    llm: _Client,
    composer: _Composer,
    query: str,
    settings: Settings,
    *,
    tenant_id: str,
    max_tokens: int,
    supports_schema: bool,
) -> Plan:
    system, version = composer.utility("planner")  # the cap is enforced by `clean`, not asked for
    try:
        res = llm.complete(
            PLANNER_ALIAS, system=system, user=query, tenant_id=tenant_id,
            max_tokens=min(settings.planner_max_tokens, max_tokens),
            schema=PLANNER_SCHEMA if supports_schema else None,
        )  # fmt: skip
    except Exception as exc:  # the planner is optional: the question is searched as written
        return Plan(prompt_version=version, error=type(exc).__name__)
    text = str(getattr(res, "text", ""))
    try:
        data = json.loads(text)
    except ValueError:
        return Plan(prompt_version=version, resolved_model_id=res.resolved_model_id, raw=text,
                    error="bad_json")  # fmt: skip
    issues = data.get("issues") if isinstance(data, dict) else None
    return Plan(
        subqueries=clean(issues, query, settings), prompt_version=version,
        resolved_model_id=res.resolved_model_id, raw=text,
    )  # fmt: skip


def planned(deps: Any, query: str, workflow: str, tenant_id: str) -> Plan | None:
    """The one place that decides whether the planner runs (answer path AND eval runner):
    only for a workflow listed in `planner_workflows`. `deps` is a ChatDeps (duck-typed here so
    this module does not import the chat service)."""
    s: Settings = deps.settings
    if workflow not in s.planner_workflows:
        return None
    spec = deps.aliases.spec(PLANNER_ALIAS)
    return plan(
        deps.llm, deps.composer, query, s, tenant_id=tenant_id,
        max_tokens=spec.max_answer_tokens,
        supports_schema=bool(getattr(deps.llm, "supports_schema", False)),
    )  # fmt: skip
