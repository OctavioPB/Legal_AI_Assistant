"""ADR-118: failed sign-ins are counted and a guessed password stops being tried.

The key is the (firm, email) pair AS SUBMITTED, whether or not that account exists, so a lockout
never tells an attacker which accounts are real. The check runs BEFORE the password is verified: a
locked pair is refused even with the right password, until the lockout ends. A second, global count
of failures per minute stops a spray of one password across many accounts. In-process state: the
API is one process (ADR-025); a multi-process deployment keeps the counts in Redis instead.
"""

from __future__ import annotations

import hashlib
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from app.settings import Settings


class LoginThrottled(Exception):
    def __init__(self, retry_after: int) -> None:
        super().__init__("login throttled")
        self.retry_after = max(1, retry_after)


def login_key(slug: str, email: str) -> str:
    """A digest, so the process memory never holds a list of e-mail addresses tried."""
    raw = f"{slug.strip().lower()}\x00{email.strip().lower()}".encode()
    return hashlib.sha256(raw).hexdigest()


@dataclass
class LoginThrottle:
    max_failures: int = 5
    window: float = 900.0
    lockout: float = 900.0
    global_per_minute: int = 30
    clock: Callable[[], float] = time.monotonic
    _fails: dict[str, deque[float]] = field(default_factory=dict)
    _locked: dict[str, float] = field(default_factory=dict)
    _global: deque[float] = field(default_factory=deque)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    @classmethod
    def from_settings(cls, s: Settings) -> LoginThrottle:
        return cls(
            max_failures=s.login_max_failures,
            window=float(s.login_window_seconds),
            lockout=float(s.login_lockout_seconds),
            global_per_minute=s.login_global_failures_per_minute,
        )

    def check(self, key: str) -> None:
        """Raise LoginThrottled if this pair is locked or failures are arriving too fast overall."""
        now = self.clock()
        with self._lock:
            until = self._locked.get(key)
            if until is not None:
                if now < until:
                    raise LoginThrottled(int(until - now) + 1)
                del self._locked[key]
                self._fails.pop(key, None)
            while self._global and now - self._global[0] >= 60:
                self._global.popleft()
            if len(self._global) >= self.global_per_minute:
                raise LoginThrottled(int(60 - (now - self._global[0])) + 1)

    def failed(self, key: str) -> None:
        now = self.clock()
        with self._lock:
            self._global.append(now)
            q = self._fails.setdefault(key, deque())
            q.append(now)
            while q and now - q[0] >= self.window:
                q.popleft()
            if len(q) >= self.max_failures:
                self._locked[key] = now + self.lockout
                q.clear()
            self._prune(now)

    def succeeded(self, key: str) -> None:
        with self._lock:
            self._fails.pop(key, None)

    def _prune(self, now: float) -> None:
        # bounded memory under a spray of distinct keys: forget pairs with no recent failure
        if len(self._fails) > 10_000:
            for k in [k for k, q in self._fails.items() if not q or now - q[-1] >= self.window]:
                del self._fails[k]
        for k in [k for k, until in self._locked.items() if until <= now]:
            del self._locked[k]
