"""The check registry.

Design goals (each one addresses a real interview gotcha):
  - **Bounded /readyz duration**: every check has a per-check timeout so one
    hung downstream can never make /readyz itself hang. The total wall-clock
    of a /readyz call is at most `max(timeout for each check)` since they run
    in parallel — not the sum.
  - **Critical vs non-critical**: a failed Redis cache shouldn't 503 a service
    that can fall back to the DB. The registry classifies "ready" as
    "every critical check passed".
  - **Side-effect-free**: running the registry never raises; failures map to
    CheckResult.ok=False with a short error string.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

from deephealth.types import Check, CheckResult


@dataclass(frozen=True)
class RegistryReport:
    """The aggregate output of running every check."""

    ready: bool
    """True iff every critical check passed."""

    degraded: bool
    """True iff at least one non-critical check failed (but no critical ones did)."""

    results: list[CheckResult]

    def to_dict(self) -> dict:
        status: str
        if not self.ready:
            status = "unready"
        elif self.degraded:
            status = "degraded"
        else:
            status = "ready"
        return {
            "status": status,
            "ready": self.ready,
            "degraded": self.degraded,
            "checks": [
                {
                    "name": r.name,
                    "ok": r.ok,
                    "latency_ms": r.latency_ms,
                    "error": r.error,
                    "timed_out": r.timed_out,
                }
                for r in self.results
            ],
        }


class Registry:
    """Holds Checks and runs them with timeouts in parallel."""

    def __init__(self, default_timeout_seconds: float = 2.0) -> None:
        self._checks: dict[str, tuple[Check, float]] = {}
        self._default_timeout = default_timeout_seconds

    def register(self, check: Check, *, timeout_seconds: float | None = None) -> None:
        """Add a check. Re-registering the same name replaces the previous one."""
        if not getattr(check, "name", None):
            raise ValueError("check must have a non-empty `name`")
        self._checks[check.name] = (check, timeout_seconds or self._default_timeout)

    def names(self) -> list[str]:
        return list(self._checks)

    async def run(self) -> RegistryReport:
        """Run every check in parallel; never raises."""
        if not self._checks:
            return RegistryReport(ready=True, degraded=False, results=[])

        async def run_one(name: str, check: Check, timeout: float) -> CheckResult:
            start = time.perf_counter()
            try:
                return await asyncio.wait_for(check.run(), timeout=timeout)
            except asyncio.TimeoutError:
                return CheckResult(
                    name=name,
                    ok=False,
                    latency_ms=int((time.perf_counter() - start) * 1000),
                    error=f"timeout after {timeout}s",
                    timed_out=True,
                )
            except Exception as exc:
                # Defensive: a misbehaving check must not be able to crash /readyz.
                return CheckResult(
                    name=name,
                    ok=False,
                    latency_ms=int((time.perf_counter() - start) * 1000),
                    error=f"{type(exc).__name__}: {exc}",
                )

        results = await asyncio.gather(
            *[run_one(name, check, timeout) for name, (check, timeout) in self._checks.items()]
        )

        critical_failed = any(
            not r.ok for r in results if self._checks[r.name][0].critical
        )
        any_failed = any(not r.ok for r in results)
        return RegistryReport(
            ready=not critical_failed,
            degraded=any_failed and not critical_failed,
            results=list(results),
        )
