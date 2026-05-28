# deephealth

[![CI](https://github.com/hayesspencer/deephealth/actions/workflows/ci.yml/badge.svg)](https://github.com/hayesspencer/deephealth/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue)](https://www.python.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Deep readiness probes for Python services. A small library that turns *"my service returns 200"* into *"my service **and its dependencies** are healthy"* — with parallel checks, per-check timeouts, and critical-vs-degraded classification. Ships a drop-in FastAPI router.

## The problem it solves

A naive health endpoint returns 200 as long as the web process is alive. But the process can be alive while the database is unreachable, the cache is down, or the disk is full. Kubernetes then keeps routing traffic to a pod that can't actually serve requests.

`deephealth` separates the two probes the way Kubernetes intends:

- **`/healthz` (liveness)** — "is this process wedged?" Always 200 if it can serve. A failure here tells the kubelet to **restart** the pod, so it must *never* depend on a downstream (or a DB blip would restart-storm your fleet).
- **`/readyz` (readiness)** — "can this pod serve real traffic right now?" Runs every dependency check. A failure pulls the pod out of the Service endpoints (draining traffic) **without** killing it, so it can recover.

## Install

```bash
pip install deephealth[fastapi,postgres,redis,http]   # pick the extras you need
```

Extras: `fastapi`, `postgres`, `redis`, `http`, or `all`. The base package has **zero dependencies** — each check imports its driver lazily, so you only install what you use.

## Quick start

```python
from fastapi import FastAPI
from deephealth import Registry
from deephealth.checks.postgres import PostgresCheck
from deephealth.checks.redis import RedisCheck
from deephealth.fastapi import build_router

registry = Registry(default_timeout_seconds=2.0)
registry.register(PostgresCheck("postgresql+asyncpg://...", critical=True))
registry.register(RedisCheck("redis://...", critical=False))  # cache → degraded, not down

app = FastAPI()
app.include_router(build_router(registry))   # adds /healthz and /readyz
```

`GET /readyz` returns:

```json
{
  "status": "ready",
  "ready": true,
  "degraded": false,
  "checks": [
    { "name": "postgres", "ok": true, "latency_ms": 4,  "error": null, "timed_out": false },
    { "name": "redis",    "ok": true, "latency_ms": 1,  "error": null, "timed_out": false }
  ]
}
```

| Situation | `/readyz` status code | `status` field |
|---|---|---|
| All checks pass | `200` | `ready` |
| A **non-critical** check fails | `200` | `degraded` |
| A **critical** check fails | `503` | `unready` |

## Design decisions (the interview talking points)

- **Checks run in parallel** (`asyncio.gather`). Total `/readyz` latency is the *slowest* check, not the *sum* — five 50ms checks complete in ~50ms, not 250ms.
- **Every check has its own timeout.** One hung downstream can never make `/readyz` itself hang. If a check exceeds its timeout, it's reported as `ok: false, timed_out: true` and the probe still returns promptly. (This is the gap most hand-rolled health endpoints have.)
- **Critical vs. non-critical.** A dead cache when you can fall back to the DB shouldn't 503 the pod and drop it from rotation. Critical failure → 503; non-critical failure → 200 + `degraded: true` so dashboards can alert without taking the service down.
- **The registry never raises.** A check that throws is caught and reported as a failed result — a buggy check can't take down the very endpoint meant to report health.
- **Liveness never runs the checks.** `/healthz` is intentionally dumb so a downstream outage can't trigger pod restarts.

## Built-in checks

| Check | Import | Verifies |
|---|---|---|
| Postgres | `deephealth.checks.postgres.PostgresCheck` | `SELECT 1` over an async SQLAlchemy engine |
| Redis | `deephealth.checks.redis.RedisCheck` | `PING` |
| HTTP | `deephealth.checks.http.HTTPCheck` | downstream returns an accepted status |
| Disk | `deephealth.checks.disk.DiskCheck` | free space above a threshold |
| Memory | `deephealth.checks.memory.MemoryCheck` | cgroup/`/proc` memory headroom (container-aware) |

## Writing your own check

A check is anything with a `name`, a `critical` flag, and an async `run()` returning a `CheckResult`:

```python
from deephealth import CheckResult

class KafkaCheck:
    name = "kafka"
    critical = True

    def __init__(self, client):
        self._client = client

    async def run(self) -> CheckResult:
        try:
            await self._client.list_topics()
        except Exception as exc:
            return CheckResult(name=self.name, ok=False, latency_ms=0, error=str(exc))
        return CheckResult(name=self.name, ok=True, latency_ms=0)

registry.register(KafkaCheck(client), timeout_seconds=1.5)
```

## Kubernetes wiring

```yaml
livenessProbe:
  httpGet: { path: /healthz, port: 8000 }
  periodSeconds: 10
  failureThreshold: 3
readinessProbe:
  httpGet: { path: /readyz, port: 8000 }
  periodSeconds: 5
  failureThreshold: 2
```

## Reference service (run it locally)

[`examples/service/`](examples/service/) is a complete FastAPI app wired to **real** Postgres + Redis via docker-compose:

```bash
docker compose -f examples/service/docker-compose.yml up --build

curl localhost:8000/readyz | jq          # 200 ready

# Take a critical dependency down:
docker compose -f examples/service/docker-compose.yml stop postgres
curl -i localhost:8000/readyz            # 503, body shows postgres failed

# Take a non-critical dependency down:
docker compose -f examples/service/docker-compose.yml stop redis
curl -i localhost:8000/readyz            # 200, status: degraded
```

## Development

```bash
pip install -e ".[dev]"
pytest -m "not integration"      # unit tests, no services needed
ruff check .

# Integration tests against real services:
docker compose -f examples/service/docker-compose.yml up -d postgres redis
TEST_POSTGRES_DSN=postgresql+asyncpg://demo:demo@localhost:5432/demo \
TEST_REDIS_URL=redis://localhost:6379/0 \
  pytest -m integration
```

## License

MIT
