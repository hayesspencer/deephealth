"""Downstream HTTP dependency check via httpx.

Verifies a downstream service returns an acceptable status. This is the check
that turns "my service returns 200" into "my service AND its downstreams are
healthy" — the gap called out in the interview-prep healthcheck script.
"""

from __future__ import annotations

from deephealth.checks._timing import measure
from deephealth.types import CheckResult


class HTTPCheck:
    def __init__(
        self,
        url: str,
        *,
        name: str = "http",
        critical: bool = True,
        method: str = "GET",
        timeout: float = 2.0,
        accept: tuple[int, ...] = (200,),
    ) -> None:
        self.name = name
        self.critical = critical
        self._url = url
        self._method = method
        self._timeout = timeout
        self._accept = accept

    async def run(self) -> CheckResult:
        import httpx

        with measure() as elapsed_ms:
            try:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    resp = await client.request(self._method, self._url)
            except Exception as exc:
                return CheckResult(
                    name=self.name,
                    ok=False,
                    latency_ms=elapsed_ms(),
                    error=f"{type(exc).__name__}: {exc}",
                )
            if resp.status_code not in self._accept:
                return CheckResult(
                    name=self.name,
                    ok=False,
                    latency_ms=elapsed_ms(),
                    error=f"unexpected status {resp.status_code}",
                )
            return CheckResult(name=self.name, ok=True, latency_ms=elapsed_ms())
