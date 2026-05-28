"""Test doubles for Check — keeps registry/router tests free of real I/O."""

from __future__ import annotations

import asyncio
import time

from deephealth.types import CheckResult


class FakeCheck:
    """A scriptable check used across tests.

    `behavior` is one of:
      - "ok"      → returns CheckResult(ok=True)
      - "fail"    → returns CheckResult(ok=False, error=...)
      - "raise"   → raises RuntimeError (registry must swallow it)
      - "sleep:N" → awaits N seconds before returning ok (timeout testing)
    """

    def __init__(self, name: str, *, critical: bool = True, behavior: str = "ok") -> None:
        self.name = name
        self.critical = critical
        self.behavior = behavior
        self.call_count = 0

    async def run(self) -> CheckResult:
        self.call_count += 1
        start = time.perf_counter()
        if self.behavior == "ok":
            return CheckResult(name=self.name, ok=True, latency_ms=0)
        if self.behavior == "fail":
            return CheckResult(name=self.name, ok=False, latency_ms=0, error="boom")
        if self.behavior == "raise":
            raise RuntimeError("kaboom")
        if self.behavior.startswith("sleep:"):
            await asyncio.sleep(float(self.behavior.split(":", 1)[1]))
            return CheckResult(
                name=self.name,
                ok=True,
                latency_ms=int((time.perf_counter() - start) * 1000),
            )
        raise AssertionError(f"unknown behavior {self.behavior}")
