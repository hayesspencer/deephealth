"""FastAPI integration: build_router(registry) -> APIRouter.

Exposes two endpoints following the Kubernetes liveness/readiness convention:

  GET /healthz  — liveness. Returns 200 as long as the process can serve. Does
                  NOT run the checks. A failing /healthz tells the kubelet to
                  restart the pod, so it must only reflect "is this process
                  wedged", never "is a downstream down" (or a DB blip would
                  trigger pod restarts — a cascading-failure footgun).

  GET /readyz   — readiness. Runs every registered check. Returns 200 when ready
                  (optionally degraded), 503 when a critical check fails. A
                  failing /readyz pulls the pod out of the Service endpoints
                  without killing it, so traffic drains while it recovers.
"""

from __future__ import annotations

from deephealth.registry import Registry


def build_router(registry: Registry, *, include_liveness: bool = True):
    """Return an APIRouter exposing /healthz and /readyz for the given registry."""
    from fastapi import APIRouter
    from fastapi.responses import JSONResponse

    router = APIRouter(tags=["health"])

    if include_liveness:
        @router.get("/healthz")
        async def healthz() -> dict:
            return {"status": "ok"}

    @router.get("/readyz")
    async def readyz() -> JSONResponse:
        report = await registry.run()
        # 503 only when a critical dependency is down. Degraded (non-critical
        # failure) still returns 200 so the pod keeps serving.
        status_code = 200 if report.ready else 503
        return JSONResponse(status_code=status_code, content=report.to_dict())

    return router
