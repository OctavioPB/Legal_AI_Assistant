"""ADR-055 (1): every pipeline in app/agents has a test that its text never moves its scope.

The same discipline as the isolation registry: a new pipeline module fails this test until it is
listed here with the test that proves a query, argument or sub-question naming another
jurisdiction changes no step's jurisdiction, matter, date or tenant."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# modules of app/agents that orchestrate model calls -> (test file, test function)
SCOPE_TESTS = {
    "compare": ("tests/agents/test_compare.py", "test_the_question_never_chooses_the_jurisdiction"),
    "planner": (
        "tests/agents/test_planner.py",
        "test_a_subquestion_naming_another_state_finds_nothing_there",
    ),
    "debate": (
        "tests/agents/test_debate.py",
        "test_an_argument_naming_another_state_moves_no_step",
    ),
}
NOT_PIPELINES = {"__init__", "budget", "runs"}  # budgets and the background runner call no model


def test_every_pipeline_module_is_registered() -> None:
    modules = {p.stem for p in (ROOT / "app" / "agents").glob("*.py")} - NOT_PIPELINES
    assert modules == set(SCOPE_TESTS), "add the new pipeline and its scope test to SCOPE_TESTS"


def test_every_registered_scope_test_exists() -> None:
    for module, (path, name) in SCOPE_TESTS.items():
        tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
        names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        assert name in names, f"{module}: {path}::{name} is missing"
