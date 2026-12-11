# ruff: noqa: F811  (pytest fixtures imported from another test module)
"""ADR-118: failed sign-ins lock the (firm, email) pair, and a spray across accounts is stopped."""

from __future__ import annotations

import pytest

from app.api.throttle import LoginThrottle, LoginThrottled, login_key
from tests.api.test_api import login, world  # noqa: F401
from tests.rag.test_retrieval import corpus  # noqa: F401  (fixture)


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_a_pair_locks_after_its_failures_and_opens_after_the_lockout() -> None:
    clock = Clock()
    t = LoginThrottle(max_failures=3, window=60, lockout=120, global_per_minute=100, clock=clock)
    k = login_key("firm-a", "Ana@A.mx ")
    assert k == login_key(" FIRM-A", "ana@a.mx")  # the pair is normalized like the login
    for _ in range(3):
        t.check(k)
        t.failed(k)
    with pytest.raises(LoginThrottled) as exc:
        t.check(k)
    assert 1 <= exc.value.retry_after <= 121
    t.check(login_key("firm-a", "mario@a.mx"))  # another account is not affected
    clock.now += 121
    t.check(k)  # the lockout ended and its failures are forgotten
    t.failed(k)
    t.check(k)


def test_failures_outside_the_window_do_not_add_up_and_a_success_resets() -> None:
    clock = Clock()
    t = LoginThrottle(max_failures=3, window=60, lockout=120, global_per_minute=100, clock=clock)
    k = login_key("f", "a@a.mx")
    t.failed(k)
    t.failed(k)
    clock.now += 61
    t.failed(k)
    t.check(k)  # only one failure inside the window
    t.failed(k)
    t.succeeded(k)
    t.failed(k)
    t.check(k)


def test_a_spray_across_accounts_is_stopped_for_a_minute() -> None:
    clock = Clock()
    t = LoginThrottle(max_failures=5, window=900, lockout=900, global_per_minute=4, clock=clock)
    for i in range(4):
        t.failed(login_key("f", f"u{i}@a.mx"))
    with pytest.raises(LoginThrottled):
        t.check(login_key("f", "new@a.mx"))
    clock.now += 60
    t.check(login_key("f", "new@a.mx"))


def test_the_api_refuses_a_locked_pair_even_with_the_right_password(world) -> None:  # type: ignore[no-untyped-def]
    client, *_ = world
    for _ in range(5):
        assert login(client, "firm-a", "ana@a.mx", "wrong-password").status_code == 401
    r = login(client, "firm-a", "ana@a.mx")  # the right password, too late
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0
    assert "access_token" not in r.text
    assert login(client, "firm-a", "mario@a.mx").status_code == 200  # a colleague signs in


def test_an_account_that_does_not_exist_locks_the_same_way(world) -> None:  # type: ignore[no-untyped-def]
    """No oracle: an attacker cannot tell real accounts by which ones lock."""
    client, *_ = world
    for _ in range(5):
        assert login(client, "firm-a", "nadie@a.mx", "x").status_code == 401
    assert login(client, "firm-a", "nadie@a.mx", "x").status_code == 429
