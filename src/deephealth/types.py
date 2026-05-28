"""Core types shared between the registry, the checks, and the HTTP layer.

The contract is intentionally minimal: a Check is anything with a `name`, a
`run()` coroutine that returns a CheckResult, and a `critical` flag that tells
the registry whether a failure should map to HTTP 503 or to a degraded-but-up
response.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class CheckResult:
    """The outcome of running one check.

    `name`          — the check's identifier (must be unique within a Registry)
    `ok`            — True if the check passed
    `latency_ms`    — wall-clock duration in milliseconds
    `error`         — short, structured error string when ok=False (no stack traces)
    `timed_out`     — True if the registry's per-check timeout fired before the check returned
    """

    name: str
    ok: bool
    latency_ms: int
    error: str | None = None
    timed_out: bool = False


@runtime_checkable
class Check(Protocol):
    """A health check is anything that exposes `name`, `critical`, and an async `run()`."""

    name: str
    critical: bool

    async def run(self) -> CheckResult:  # pragma: no cover — protocol method
        ...
