"""Disk headroom check — fails when free space falls below a threshold.

A service whose disk is about to fill can return 200 right up until the moment
it can't write a log line or temp file and falls over. This makes "running low
on disk" a first-class readiness signal.
"""

from __future__ import annotations

import shutil

from deephealth.checks._timing import measure
from deephealth.types import CheckResult


class DiskCheck:
    def __init__(
        self,
        path: str = "/",
        *,
        name: str = "disk",
        critical: bool = False,
        min_free_pct: float = 10.0,
    ) -> None:
        self.name = name
        self.critical = critical
        self._path = path
        self._min_free_pct = min_free_pct

    async def run(self) -> CheckResult:
        with measure() as elapsed_ms:
            try:
                usage = shutil.disk_usage(self._path)
            except OSError as exc:
                return CheckResult(
                    name=self.name,
                    ok=False,
                    latency_ms=elapsed_ms(),
                    error=f"{type(exc).__name__}: {exc}",
                )
            free_pct = usage.free / usage.total * 100
            if free_pct < self._min_free_pct:
                return CheckResult(
                    name=self.name,
                    ok=False,
                    latency_ms=elapsed_ms(),
                    error=f"free {free_pct:.1f}% < min {self._min_free_pct}%",
                )
            return CheckResult(name=self.name, ok=True, latency_ms=elapsed_ms())
