"""ADR-094: the operator's tool over lawyers' review files (no database, no model)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from evals.reviews import agreement, candidates, cohen_kappa, load, main, summary


def _review(
    rid: str, f: str = "yes", a: str = "yes", c: str = "yes", note: str = ""
) -> dict[str, object]:
    return {"request_id": rid, "question": f"Pregunta {rid}", "answer": "…", "cited": ["MX-FED-LFT-ART47-v1"],
            "language": "es", "jurisdiction": {"country": "MX", "level": "federal", "state_code": None,
            "municipality": None}, "persona": "labor", "include_historical": False, "faithful": f,
            "applicable": a, "complete": c, "note": note}  # fmt: skip


def _file(tmp: Path, name: str, rows: list[dict[str, object]]) -> str:
    p = tmp / name
    p.write_text(json.dumps(rows), encoding="utf-8")
    return str(p)


def test_kappa_matches_the_textbook_and_says_when_it_cannot_be_computed() -> None:
    # perfect agreement with variation: 1; agreement at chance level: 0
    assert cohen_kappa(["yes", "no", "yes", "no"], ["yes", "no", "yes", "no"]) == 1.0
    assert cohen_kappa(["yes", "yes", "no", "no"], ["yes", "no", "yes", "no"]) == 0.0
    # Cohen (1960)-style worked example: 20 items, p_o = 0.7, p_e = 0.5 -> 0.4
    a = ["yes"] * 10 + ["no"] * 10
    b = ["yes"] * 7 + ["no"] * 3 + ["yes"] * 3 + ["no"] * 7
    assert round(cohen_kappa(a, b) or 0, 3) == 0.4
    assert cohen_kappa([], []) is None and cohen_kappa(["yes", "yes"], ["yes", "yes"]) is None


def test_a_file_must_name_its_reviewer_and_hold_valid_grades(tmp_path: Path) -> None:
    good = _file(tmp_path, "ana.json", [_review("a")])
    assert load(f"{good}=lawyer:ana")[0] == "lawyer:ana"
    with pytest.raises(SystemExit):
        load(good)
    bad = _file(tmp_path, "bad.json", [_review("a", f="maybe")])
    with pytest.raises(SystemExit):
        load(f"{bad}=lawyer:ana")


def test_summary_counts_and_agreement_joins_on_the_same_answers(tmp_path: Path) -> None:
    ana = load(
        _file(tmp_path, "ana.json", [_review("1"), _review("2", f="no"), _review("3")])
        + "=lawyer:ana"
    )
    luis = load(
        _file(tmp_path, "luis.json", [_review("1"), _review("2", f="no"), _review("9")])
        + "=lawyer:luis"
    )
    s = summary([ana, luis])
    assert s["reviews"] == 6 and s["faithful"]["counts"] == {"yes": 4, "partial": 0, "no": 2}
    assert s["faithful"]["yes"]["k"] == 4 and s["faithful"]["yes"]["n"] == 6
    g = agreement([ana, luis])
    assert g["shared_answers"] == 2 and g["faithful"] == 1.0 and g["applicable"] is None


def test_only_faithful_and_applicable_answers_become_candidates_and_never_a_suite(
    tmp_path: Path,
) -> None:
    ana = load(_file(tmp_path, "ana.json", [_review("1", note="Cita bien el art. 47"), _review("2", a="partial"),
                                            _review("3", f="no")]) + "=lawyer:ana")  # fmt: skip
    luis = load(_file(tmp_path, "luis.json", [_review("1")]) + "=lawyer:luis")
    rows = candidates([ana, luis])
    assert (
        len(rows) == 1
        and rows[0]["query"] == "Pregunta 1"
        and rows[0]["reviewed_by"] == "lawyer:ana"
    )
    assert rows[0]["gold_chunks"] == ["MX-FED-LFT-ART47-v1"] and rows[0][
        "gold_answer_criteria"
    ] == ["Cita bien el art. 47"]
    out = tmp_path / "candidates_lawyer_v1.jsonl"
    assert main(["candidates", f"{tmp_path / 'ana.json'}=lawyer:ana", "--out", str(out)]) == 0
    assert len(out.read_text(encoding="utf-8").splitlines()) == 1
    with pytest.raises(SystemExit):
        main(
            [
                "candidates",
                f"{tmp_path / 'ana.json'}=lawyer:ana",
                "--out",
                str(tmp_path / "golden_v2.jsonl"),
            ]
        )
