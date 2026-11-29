"""ADR-058: automatic sparring rounds between the opposing-counsel role and the strengthening role.

The user writes the argument once. Round k is two steps, each the ordinary validated answer path of
the case conversation (ADR-016 d): ATTACK the current argument (`adversarial`), then STRENGTHEN it
(`argumentar`) with the attack in the history. The argument of round 1 is the user's text, as
written; the argument of round k > 1 is round k-1's strengthened answer, which is already on screen
under its own label: no model text is ever stored as the user's.

Code, not a model, decides when to stop (ADR-055 (4), (5)): a refused step ends the debate and the
run says which step refused (nothing fills the gap); a strengthened argument that repeats the
previous round (same cited units and near-identical text) ends it; cancel, the time budget and the
rate limit end it before the next step, never inside one. There is no judge of who "won"
(anti-roadmap: trial-outcome prediction).
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.agents.budget import Budget
from app.chat.service import MAX_QUERY_CHARS

DebateAction = Literal["attack", "strengthen"]
StepStatus = Literal["pending", "answered", "refused", "not_run", "error"]
ORDER: tuple[DebateAction, ...] = ("attack", "strengthen")


class StepOutcome(BaseModel):
    """What one stored step produced (the message itself is in the conversation)."""

    model_config = ConfigDict(frozen=True)

    status: Literal["answered", "refused"]
    seq: int  # the assistant message's seq in the conversation
    content: str
    cited: tuple[str, ...]
    refusal_reason: str | None = None


# action, argument text, round number -> the stored step. Raises on a failure of the call.
StepFn = Callable[[DebateAction, str, int], StepOutcome]

_MARKERS = re.compile(
    r"\[cite:[^\]]*\]|\[razonamiento estrat[eé]gico\]|\[an[aá]lisis propio\]"
    r"|\[strategic reasoning\]|</?insuficiente>",
    re.IGNORECASE,
)


def argument_of(answer: str) -> str:
    """The next round's argument: the strengthened answer with the system's markers removed (the
    search arms must not match citation ids), clipped at a sentence end to the query limit."""
    t = " ".join(_MARKERS.sub(" ", answer).split())
    if len(t) <= MAX_QUERY_CHARS:
        return t
    cut = t[:MAX_QUERY_CHARS]
    end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    return cut[: end + 1] if end > MAX_QUERY_CHARS // 2 else cut


def repeats(prev: StepOutcome, cur: StepOutcome, ratio: float) -> bool:
    """Code's repetition test: the same cited units and near-identical text."""
    if set(prev.cited) != set(cur.cited):
        return False
    return difflib.SequenceMatcher(None, prev.content, cur.content).ratio() >= ratio


def pending_steps(rounds: int) -> list[dict[str, object]]:
    return [
        {"round": r, "action": a, "status": "pending"} for r in range(1, rounds + 1) for a in ORDER
    ]


def run_debate(
    argument: str,
    rounds: int,
    step: StepFn,
    *,
    budget: Budget,
    repeat_ratio: float,
    before_step: Callable[[], None] | None = None,
    error_code: Callable[[Exception], str] = lambda _e: "internal",
    on_start: Callable[[int, DebateAction], None] | None = None,
    on_step: Callable[[list[dict[str, object]]], None] | None = None,
) -> tuple[list[dict[str, object]], str | None]:
    """Runs the rounds; returns every step's record and the reason the debate stopped early (None:
    every round ran). `before_step` (cancel, rate limit) may raise: the remaining steps are then
    `not_run` with its code."""
    steps = pending_steps(rounds)
    stop: str | None = None
    current = argument
    last_strength: StepOutcome | None = None
    for i, rec in enumerate(steps):
        rnd, action = int(rec["round"]), rec["action"]  # type: ignore[call-overload]
        stop = stop or budget.exhausted()
        if stop is None and before_step is not None:
            try:
                before_step()
            except Exception as exc:
                stop = error_code(exc)
        if stop is not None:
            steps[i] = {**rec, "status": "not_run", "reason": stop}
            continue
        budget.take()
        if on_start is not None:
            on_start(rnd, action)  # type: ignore[arg-type]
        try:
            out = step(action, current, rnd)  # type: ignore[arg-type]
        except Exception as exc:  # the call failed: nothing was stored for this step
            stop = error_code(exc)
            steps[i] = {**rec, "status": "error", "reason": stop}
            if on_step is not None:
                on_step(steps)
            continue
        steps[i] = {**rec, "status": out.status, "seq": out.seq, "reason": out.refusal_reason}
        if out.status == "refused":
            stop = "refused_step"  # ADR-055 (4): the run says which step refused
        elif action == "strengthen":
            if last_strength is not None and repeats(last_strength, out, repeat_ratio):
                stop = "repetition"
            last_strength = out
            current = argument_of(out.content) or current
        if on_step is not None:
            on_step(steps)
    return steps, stop
