"""ADR-058: automatic sparring rounds, the pure loop and the routes over Postgres+RLS."""

# ruff: noqa: F811  (pytest fixtures imported from the modules that define them)

from __future__ import annotations

from itertools import count

import pytest

from app.agents.budget import Budget
from app.agents.debate import StepOutcome, argument_of, repeats, run_debate
from app.chat.service import MAX_QUERY_CHARS
from tests.agents.test_compare import Deferred
from tests.api.test_api import auth, world  # noqa: F401  (fixture)
from tests.api.test_conversations import create, send
from tests.rag.test_retrieval import corpus  # noqa: F401  (fixture)

CASE = {"side": "actor", "facts": "La trabajadora fue despedida sin aviso escrito.", "claim": "Reinstalación"}  # fmt: skip
ARG = "Artículo 47 rescisión: el trabajador no incurrió en faltas de probidad u honradez."


# ── the loop (no database) ─────────────────────────────────────────────────────────────────────
def out(
    status: str = "answered", content: str = "texto", cited: tuple[str, ...] = ("A",)
) -> StepOutcome:
    return StepOutcome(status=status, seq=1, content=content, cited=cited)  # type: ignore[arg-type]


class Script:
    """A step function that answers from a list and records what it was asked."""

    def __init__(self, outcomes: list[StepOutcome | Exception]) -> None:
        self.outcomes, self.calls = list(outcomes), []  # type: ignore[var-annotated]

    def __call__(self, action: str, query: str, rnd: int) -> StepOutcome:
        self.calls.append((rnd, action, query))
        o = self.outcomes.pop(0)
        if isinstance(o, Exception):
            raise o
        return o


def budget(steps: int = 10) -> Budget:
    return Budget(steps, 600)


def test_the_next_argument_is_the_strengthened_answer_without_markers() -> None:
    a = "Primero [cite: MX-FED-LFT-ART47-v1] y luego. [razonamiento estratégico] Además  esto."
    assert argument_of(a) == "Primero y luego. Además esto."
    long = ("Una frase completa. " * 400).strip()
    got = argument_of(long)
    assert len(got) <= MAX_QUERY_CHARS and got.endswith(".")


def test_repetition_needs_the_same_sources_and_near_identical_text() -> None:
    assert repeats(out(content="abc " * 50), out(content="abc " * 50), 0.9)
    assert not repeats(out(content="abc " * 50), out(content="abc " * 50, cited=("B",)), 0.9)
    assert not repeats(out(content="uno dos tres"), out(content="otra cosa distinta"), 0.9)


def test_rounds_alternate_and_each_attacks_the_last_strengthened_argument() -> None:
    s = Script([out(content="ataque 1"), out(content="Reforzado uno [cite: X].", cited=("X",)),
                out(content="ataque 2"), out(content="Reforzado dos.", cited=("Y",))])  # fmt: skip
    steps, stop = run_debate(ARG, 2, s, budget=budget(), repeat_ratio=0.9)
    assert stop is None
    assert [(c[0], c[1]) for c in s.calls] == [(1, "attack"), (1, "strengthen"), (2, "attack"),
                                               (2, "strengthen")]  # fmt: skip
    assert s.calls[0][2] == s.calls[1][2] == ARG  # round 1 argues the user's text, as written
    assert s.calls[2][2] == s.calls[3][2] == "Reforzado uno ."  # round 2: round 1's, unmarked
    assert [st["status"] for st in steps] == ["answered"] * 4


def test_a_refused_step_ends_the_debate_and_says_which_one() -> None:
    s = Script([out(), out(status="refused", content="", cited=())])
    steps, stop = run_debate(ARG, 2, s, budget=budget(), repeat_ratio=0.9)
    assert stop == "refused_step" and len(s.calls) == 2
    assert [(st["action"], st["status"]) for st in steps] == [
        ("attack", "answered"), ("strengthen", "refused"), ("attack", "not_run"), ("strengthen", "not_run"),
    ]  # fmt: skip
    assert {st.get("reason") for st in steps[2:]} == {"refused_step"}


def test_a_repeated_strengthened_argument_ends_the_debate() -> None:
    same = out(content="El mismo argumento reforzado " * 10, cited=("X",))
    s = Script([out(), same, out(), same, out(), same])
    steps, stop = run_debate(ARG, 3, s, budget=budget(), repeat_ratio=0.9)
    assert stop == "repetition" and len(s.calls) == 4
    assert [st["status"] for st in steps[4:]] == ["not_run", "not_run"]


def test_a_failing_call_is_an_error_and_nothing_after_it_runs() -> None:
    s = Script([out(), RuntimeError("down")])
    steps, stop = run_debate(ARG, 1, s, budget=budget(), repeat_ratio=0.9,
                             error_code=lambda _e: "llm_unavailable")  # fmt: skip
    assert stop == "llm_unavailable"
    assert (steps[1]["status"], steps[1]["reason"]) == ("error", "llm_unavailable")


def test_the_time_budget_stops_before_a_step_never_inside_one() -> None:
    ticks = count(step=400)  # each look at the clock is 400 s later; the budget is 600 s
    s = Script([out()] * 4)
    steps, stop = run_debate(ARG, 2, s, budget=Budget(4, 600, lambda: float(next(ticks))),
                             repeat_ratio=0.9)  # fmt: skip
    assert stop == "budget_time" and len(s.calls) == 1
    assert [st["status"] for st in steps] == ["answered", "not_run", "not_run", "not_run"]


def test_the_settings_bound_the_debate() -> None:
    from app.settings import Settings

    for bad in ({"debate_max_rounds": 0}, {"debate_max_rounds": 6}, {"debate_repeat_ratio": 0.2}):
        with pytest.raises(ValueError):
            Settings(**bad)  # type: ignore[arg-type]


# ── the routes ─────────────────────────────────────────────────────────────────────────────────
def test_a_debate_adds_validated_rounds_to_the_case(world) -> None:  # type: ignore[no-untyped-def]
    client, _, llm, corpus, *_ = world
    h = auth(client)
    conv = create(client, h, corpus, kind="case", title="Despido", case=CASE)
    assert client.get(f"/conversations/{conv['id']}/debate", headers=h).json() is None
    r = client.post(
        f"/conversations/{conv['id']}/debate", json={"text": ARG, "rounds": 2}, headers=h
    )
    assert r.status_code == 202, r.text
    run = client.get(f"/conversations/{conv['id']}/debate", headers=h).json()
    assert run["kind"] == "debate" and run["status"] == "done" and run["rounds"] == 2
    msgs = client.get(f"/conversations/{conv['id']}", headers=h).json()["messages"]
    # the user's argument is stored ONCE, as theirs; every step is an assistant message of its round
    assert [(m["role"], m["action"], m["debate_round"], m["status"]) for m in msgs] == [
        ("user", "attack", None, None), ("assistant", "attack", 1, "answered"),
        ("assistant", "strengthen", 1, "answered"), ("assistant", "attack", 2, "refused"),
    ]  # fmt: skip
    assert msgs[0]["content"] == ARG
    attack, strengthen = llm.calls  # one model call per step that passed the gate
    assert "abogado de la contraparte" in attack["system"]
    assert "FUNDAMENTOS NORMATIVOS" in strengthen["system"]
    # round 1 argued the user's text; round 2 attacked round 1's strengthened answer, which the
    # tiny test corpus cannot support: the gate refused it before any model call, and the run says
    # which step refused instead of filling the gap (ADR-055 (4))
    assert ARG in llm.calls[0]["user"] and ARG in llm.calls[1]["user"]
    assert msgs[3]["refusal_reason"] == "retrieval.below_threshold"
    assert run["stop_reason"] == "refused_step"
    assert [(c["status"], c.get("seq")) for c in run["cells"]] == [
        ("answered", 2), ("answered", 3), ("refused", 4), ("not_run", None),
    ]  # fmt: skip


def test_a_debate_is_only_for_cases_and_bounded(world) -> None:  # type: ignore[no-untyped-def]
    client, state, llm, corpus, *_ = world
    h = auth(client)
    chat = create(client, h, corpus)
    r = client.post(
        f"/conversations/{chat['id']}/debate", json={"text": ARG, "rounds": 1}, headers=h
    )
    assert (r.status_code, r.json()["code"]) == (422, "debate_needs_case")
    conv = create(client, h, corpus, kind="case", title="Despido", case=CASE)
    too_many = state.settings.debate_max_rounds + 1
    r = client.post(f"/conversations/{conv['id']}/debate", json={"text": ARG, "rounds": too_many},
                    headers=h)  # fmt: skip
    assert (r.status_code, r.json()["code"]) == (422, "debate_rounds")
    assert llm.calls == []


def test_while_a_debate_runs_the_case_takes_no_other_turn(world) -> None:  # type: ignore[no-untyped-def]
    client, state, llm, corpus, *_ = world
    state.pipelines = Deferred()
    h = auth(client)
    conv = create(client, h, corpus, kind="case", title="Despido", case=CASE)
    url = f"/conversations/{conv['id']}"
    assert (
        client.post(f"{url}/debate", json={"text": ARG, "rounds": 2}, headers=h).status_code == 202
    )
    r = client.post(f"{url}/messages/stream", json={"text": "otra", "action": "attack"}, headers=h)
    assert (r.status_code, r.json()["code"]) == (409, "debate_running")
    r = client.post(f"{url}/debate", json={"text": ARG, "rounds": 1}, headers=h)
    assert (r.status_code, r.json()["code"]) == (409, "debate_running")
    assert client.post(f"{url}/debate/cancel", headers=h).status_code == 202
    state.pipelines.run_all()
    run = client.get(f"{url}/debate", headers=h).json()
    assert run["status"] == "cancelled" and llm.calls == []
    assert client.get(url, headers=h).json()["messages"] == []
    send(client, h, conv["id"], ARG, "attack")  # the case takes turns again


def test_a_colleague_cannot_see_or_stop_my_debate(world) -> None:  # type: ignore[no-untyped-def]
    client, state, _, corpus, *_ = world
    state.pipelines = Deferred()
    h = auth(client)
    conv = create(client, h, corpus, kind="case", title="Despido", case=CASE)
    client.post(f"/conversations/{conv['id']}/debate", json={"text": ARG, "rounds": 1}, headers=h)
    other = auth(client, email="mario@a.mx")
    assert client.get(f"/conversations/{conv['id']}/debate", headers=other).status_code == 404
    assert (
        client.post(f"/conversations/{conv['id']}/debate/cancel", headers=other).status_code == 404
    )
    assert client.get("/compare/runs", headers=h).json() == []  # a debate is not a comparison


def test_an_argument_naming_another_state_moves_no_step(world) -> None:  # type: ignore[no-untyped-def]
    """ADR-055 (1) for the debate: the argument's text never widens or moves the case's scope."""
    client, _, _, corpus, *_ = world
    h = auth(client)
    conv = create(client, h, corpus, kind="case", title="Posesión", case=CASE,
                  jurisdiction_id=corpus["nl"])  # fmt: skip
    text_ = "Artículo 1148 posesión en Jalisco, Código Civil del Estado de Jalisco"
    r = client.post(f"/conversations/{conv['id']}/debate", json={"text": text_, "rounds": 1},
                    headers=h)  # fmt: skip
    assert r.status_code == 202, r.text
    got = client.get(f"/conversations/{conv['id']}", headers=h).json()
    assert conv["jurisdiction_id"] == corpus["nl"]
    assert got.get("jurisdiction_id", corpus["nl"]) == corpus["nl"]
    assert len(got["messages"]) >= 2  # the argument and at least the first step ran
    for m in got["messages"]:
        for c in m.get("citations") or []:
            assert "-JAL-" not in c["cite_id"], c
