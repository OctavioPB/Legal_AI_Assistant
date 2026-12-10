"""Pure-logic suites: no database. Overrides the autouse DB cleanup of tests/conftest.py; a test
of this package that does use the database still gets it (ADR-116)."""

from __future__ import annotations

import pytest

from tests.helpers import DB_FIXTURES


@pytest.fixture(autouse=True)
def clean_data(request: pytest.FixtureRequest) -> None:
    if DB_FIXTURES.intersection(request.fixturenames):
        request.getfixturevalue("db_cleanup")
