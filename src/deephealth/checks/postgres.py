"""Postgres connectivity check via SQLAlchemy async engine.

Runs `SELECT 1`. A connection that opens but can't execute a trivial query
(e.g. the DB is up but read-only-frozen, or out of connections) still fails —
which is the point of a *deep* check vs. a TCP-port probe.
"""

from __future__ import annotations

from deephealth.checks._timing import measure
from deephealth.types import CheckResult


class PostgresCheck:
    def __init__(
        self,
        dsn: str,
        *,
        name: str = "postgres",
        critical: bool = True,
        query: str = "SELECT 1",
    ) -> None:
        self.name = name
        self.critical = critical
        self._dsn = dsn
        self._query = query
        self._engine = None  # lazily created so import never touches the network

    def _get_engine(self):
        if self._engine is None:
            from sqlalchemy.ext.asyncio import create_async_engine

            # Small pool: this is a health probe, not a workload.
            self._engine = create_async_engine(self._dsn, pool_size=1, max_overflow=0)
        return self._engine

    async def run(self) -> CheckResult:
        from sqlalchemy import text

        with measure() as elapsed_ms:
            try:
                engine = self._get_engine()
                async with engine.connect() as conn:
                    await conn.execute(text(self._query))
            except Exception as exc:
                return CheckResult(
                    name=self.name,
                    ok=False,
                    latency_ms=elapsed_ms(),
                    error=f"{type(exc).__name__}: {exc}",
                )
            return CheckResult(name=self.name, ok=True, latency_ms=elapsed_ms())

    async def aclose(self) -> None:
        if self._engine is not None:
            await self._engine.dispose()
