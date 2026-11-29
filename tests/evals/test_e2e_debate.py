"""ADR-058: the code-only scoring of debate sessions (evals/e2e/debate.py)."""

from __future__ import annotations

from typing import Any

from evals.e2e.debate import ON_CASE, on_case, score_session, summarize

STEMS = ON_CASE["laboral_01"]
A47 = "MX-FED-LFT-ART47-CAPUT-v2026.11"
A784 = "MX-FED-LFT-ART784-v2026.11"
OFF = "MX-FED-LFT-ART436-v2026.11"


def msg(seq: int, rnd: int, action: str, cites: list[str], content: str = "texto",
        status: str = "answered") -> dict[str, Any]:  # fmt: skip
    return {"seq": seq, "role": "assistant", "action": action, "debate_round": rnd,
            "status": status, "content": content,
            "citations": [{"cite_id": c} for c in cites], "request_id": f"r{seq}"}  # fmt: skip


def trace(*verdicts: dict[str, Any]) -> dict[str, Any]:
    return {"attempts": [{"verdict": v} for v in verdicts]}


def session(messages: list[dict[str, Any]], traces: dict[str, Any], rounds: int = 2,
            stop: str | None = None) -> dict[str, Any]:  # fmt: skip
    steps = [{"status": m["status"]} for m in messages]
    steps += [{"status": "not_run"}] * (2 * rounds - len(messages))
    return {"argument_id": "D1", "rounds": rounds, "steps": steps, "messages": messages,
            "traces": traces, "stop_reason": stop, "status": "done", "seconds": 100.0}  # fmt: skip


def test_on_case_matches_whole_article_stems_only() -> None:
    assert on_case(A47, STEMS) and on_case("MX-FED-LFT-ART47-FRACII-v2026.11", STEMS)
    assert not on_case("MX-FED-LFT-ART470-v2026.11", STEMS)  # art. 470 is not art. 47
    assert not on_case(OFF, STEMS)


def test_a_session_is_scored_by_code() -> None:
    long = "El mismo argumento fortalecido " * 20
    s = session(
        [msg(2, 1, "attack", [A47]), msg(3, 1, "strengthen", [A47], long),
         msg(4, 2, "attack", [A47, OFF]), msg(5, 2, "strengthen", [A47], long)],
        {"3": trace({"invalid": ["X"]}, {"invalid": []}), "5": trace({"invalid": []})},
    )  # fmt: skip
    got = score_session(s, STEMS)
    assert got["rounds_completed"] == 2 and got["steps"]["answered"] == 4
    assert (got["invalid_delivered"], got["invalid_caught"], got["regenerations"]) == (0, 1, 1)
    r1, r2 = got["per_round"]
    assert (r1["cited"], r1["new_sources"], r1["on_case_share"]) == (1, 1, 1.0)
    assert (r2["cited"], r2["new_sources"], r2["on_case_share"]) == (2, 1, 0.5)  # drift signal
    assert r1["repetition_vs_previous"] is None
    assert r2["repetition_vs_previous"] == {"ratio": 1.0, "same_sources": True}


def test_a_refused_step_ends_the_count_and_cites_nothing() -> None:
    s = session([msg(2, 1, "attack", [A47]), msg(3, 1, "strengthen", [], "", "refused")],
                {}, rounds=2, stop="refused_step")  # fmt: skip
    got = score_session(s, STEMS)
    assert got["rounds_completed"] == 0 and got["stop_reason"] == "refused_step"
    assert got["steps"] == {"answered": 1, "refused": 1, "not_run": 2, "error": 0}
    assert got["per_round"][1]["cited"] == 0 and got["per_round"][1]["on_case_share"] is None


def test_a_delivered_invalid_citation_is_counted() -> None:
    s = session([msg(2, 1, "attack", [A47])], {"2": trace({"invalid": ["BAD"], "refused": False})},
                rounds=1)  # fmt: skip
    assert score_session(s, STEMS)["invalid_delivered"] == 1


def test_a_refused_step_delivered_nothing_even_if_its_attempts_had_invalid_ids() -> None:
    """Found in the first run (2026-11-28): steps the validator rejected twice and the system refused
    were counted as delivering their attempts' invalid ids."""
    s = session([msg(2, 1, "attack", [], "", "refused")],
                {"2": trace({"invalid": ["A B"]}, {"invalid": ["A B"]})}, rounds=1)  # fmt: skip
    got = score_session(s, STEMS)
    assert (got["invalid_delivered"], got["invalid_caught"], got["regenerations"]) == (0, 1, 1)


def test_the_summary_keeps_denominators() -> None:
    a = score_session(session([msg(2, 1, "attack", [A47]), msg(3, 1, "strengthen", [A784])], {},
                              rounds=1), STEMS)  # fmt: skip
    b = score_session(session([msg(2, 1, "attack", [OFF]), msg(3, 1, "strengthen", [], "", "refused")],
                              {}, rounds=1, stop="refused_step"), STEMS)  # fmt: skip
    s = summarize([a, b])
    assert s["sessions"] == 2 and s["rounds_completed"] == "1/2"
    assert s["stop_reasons"] == {"None": 1, "refused_step": 1}
    assert s["by_round"][1] == {"on_case": 2, "cited": 3, "new_sources": 3, "sessions": 2}
    assert s["invalid_delivered"] == 0
