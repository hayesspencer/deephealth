"""Memory headroom check.

Reads available memory from the cgroup (container-aware) when possible, falling
back to /proc/meminfo, then to a no-op "ok" on platforms without either (macOS
dev machines). This matters in Kubernetes: the host may have plenty of RAM while
*this container's* cgroup limit is nearly exhausted.
"""

from __future__ import annotations

from pathlib import Path

from deephealth.checks._timing import measure
from deephealth.types import CheckResult

_CGROUP_V2_CURRENT = Path("/sys/fs/cgroup/memory.current")
_CGROUP_V2_MAX = Path("/sys/fs/cgroup/memory.max")
_MEMINFO = Path("/proc/meminfo")


def _read_int(p: Path) -> int | None:
    try:
        return int(p.read_text().strip())
    except (OSError, ValueError):
        return None


def _cgroup_free_pct() -> float | None:
    """Free percentage within the container's cgroup v2 memory limit, if set."""
    raw_max = None
    try:
        raw_max = _CGROUP_V2_MAX.read_text().strip()
    except OSError:
        return None
    if raw_max == "max":  # no limit set
        return None
    try:
        limit = int(raw_max)
    except ValueError:
        return None
    current = _read_int(_CGROUP_V2_CURRENT)
    if not limit or current is None:
        return None
    return (limit - current) / limit * 100


def _meminfo_free_pct() -> float | None:
    try:
        text = _MEMINFO.read_text()
    except OSError:
        return None
    total = available = None
    for line in text.splitlines():
        if line.startswith("MemTotal:"):
            total = int(line.split()[1])
        elif line.startswith("MemAvailable:"):
            available = int(line.split()[1])
    if not total or available is None:
        return None
    return available / total * 100


class MemoryCheck:
    def __init__(
        self,
        *,
        name: str = "memory",
        critical: bool = False,
        min_free_pct: float = 5.0,
    ) -> None:
        self.name = name
        self.critical = critical
        self._min_free_pct = min_free_pct

    async def run(self) -> CheckResult:
        with measure() as elapsed_ms:
            free_pct = _cgroup_free_pct()
            if free_pct is None:
                free_pct = _meminfo_free_pct()
            if free_pct is None:
                # No readable source (e.g. macOS) — report ok rather than false alarm.
                return CheckResult(
                    name=self.name,
                    ok=True,
                    latency_ms=elapsed_ms(),
                    error="memory source unavailable; skipped",
                )
            if free_pct < self._min_free_pct:
                return CheckResult(
                    name=self.name,
                    ok=False,
                    latency_ms=elapsed_ms(),
                    error=f"free {free_pct:.1f}% < min {self._min_free_pct}%",
                )
            return CheckResult(name=self.name, ok=True, latency_ms=elapsed_ms())
