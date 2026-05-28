"""Reference service showing deephealth wired to real dependencies.

Run locally with docker-compose (see examples/service/docker-compose.yml):

    docker compose -f examples/service/docker-compose.yml up --build

Then:
    curl localhost:8000/healthz        # always 200
    curl localhost:8000/readyz | jq    # 200 ready; 503 if Postgres is down

Demo the failure:
    docker compose -f examples/service/docker-compose.yml stop postgres
    curl -i localhost:8000/readyz      # 503, body shows which check failed
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from deephealth import Registry
from deephealth.checks.disk import DiskCheck
from deephealth.checks.memory import MemoryCheck
from deephealth.checks.postgres import PostgresCheck
from deephealth.checks.redis import RedisCheck
from deephealth.fastapi import build_router

POSTGRES_DSN = os.environ.get(
    "POSTGRES_DSN", "postgresql+asyncpg://demo:demo@postgres:5432/demo"
)
REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0")

# Build the registry once at import. Checks are cheap to hold; they open
# connections lazily on first run.
registry = Registry(default_timeout_seconds=2.0)
_postgres = PostgresCheck(POSTGRES_DSN, critical=True)
_redis = RedisCheck(REDIS_URL, critical=False)  # cache failure → degraded, not down
registry.register(_postgres, timeout_seconds=2.0)
registry.register(_redis, timeout_seconds=1.0)
registry.register(DiskCheck(path="/", min_free_pct=10.0, critical=False))
registry.register(MemoryCheck(min_free_pct=5.0, critical=False))


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    # Clean up pooled connections on shutdown.
    await _postgres.aclose()
    await _redis.aclose()


app = FastAPI(title="deephealth-reference", lifespan=lifespan)
app.include_router(build_router(registry))


@app.get("/")
async def root() -> dict:
    return {
        "service": "deephealth-reference",
        "checks": registry.names(),
        "hint": "GET /readyz for the deep readiness probe",
    }
