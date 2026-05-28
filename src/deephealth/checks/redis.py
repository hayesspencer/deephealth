"""Redis connectivity check via redis.asyncio PING."""

from __future__ import annotations

from deephealth.checks._timing import measure
from deephealth.types import CheckResult


class RedisCheck:
    def __init__(
        self,
        url: str,
        *,
        name: str = "redis",
        critical: bool = False,  # cache is usually non-critical; override per service
        socket_timeout: float = 1.0,
    ) -> None:
        self.name = name
        self.critical = critical
        self._url = url
        self._socket_timeout = socket_timeout
        self._client = None

    def _get_client(self):
        if self._client is None:
            import redis.asyncio as redis_async

            self._client = redis_async.from_url(
                self._url, socket_timeout=self._socket_timeout
            )
        return self._client

    async def run(self) -> CheckResult:
        with measure() as elapsed_ms:
            try:
                client = self._get_client()
                pong = await client.ping()
                if not pong:
                    return CheckResult(
                        name=self.name,
                        ok=False,
                        latency_ms=elapsed_ms(),
                        error="PING returned falsy",
                    )
            except Exception as exc:
                return CheckResult(
                    name=self.name,
                    ok=False,
                    latency_ms=elapsed_ms(),
                    error=f"{type(exc).__name__}: {exc}",
                )
            return CheckResult(name=self.name, ok=True, latency_ms=elapsed_ms())

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
