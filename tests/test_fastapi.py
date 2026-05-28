"""Tests for the FastAPI router via TestClient."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from deephealth import Registry
from deephealth.fastapi import build_router
from tests._fakes import FakeCheck


def make_client(registry: Registry) -> TestClient:
    app = FastAPI()
    app.include_router(build_router(registry))
    return TestClient(app)


def test_healthz_always_ok_even_with_failing_checks():
    reg = Registry()
    reg.register(FakeCheck("db", critical=True, behavior="fail"))
    client = make_client(reg)
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_readyz_200_when_all_ok():
    reg = Registry()
    reg.register(FakeCheck("db"))
    r = make_client(reg).get("/readyz")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ready"
    assert body["ready"] is True
    assert body["checks"][0]["name"] == "db"


def test_readyz_503_when_critical_fails():
    reg = Registry()
    reg.register(FakeCheck("db", critical=True, behavior="fail"))
    r = make_client(reg).get("/readyz")
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "unready"
    assert body["ready"] is False
    assert body["checks"][0]["error"] == "boom"


def test_readyz_200_degraded_when_noncritical_fails():
    reg = Registry()
    reg.register(FakeCheck("db", critical=True, behavior="ok"))
    reg.register(FakeCheck("cache", critical=False, behavior="fail"))
    r = make_client(reg).get("/readyz")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "degraded"
    assert body["ready"] is True
    assert body["degraded"] is True


def test_readyz_structured_body_includes_latency_and_timeout_fields():
    reg = Registry()
    reg.register(FakeCheck("db"))
    body = make_client(reg).get("/readyz").json()
    check = body["checks"][0]
    assert set(check.keys()) == {"name", "ok", "latency_ms", "error", "timed_out"}


def test_can_omit_liveness():
    reg = Registry()
    app = FastAPI()
    app.include_router(build_router(reg, include_liveness=False))
    client = TestClient(app)
    assert client.get("/healthz").status_code == 404
    assert client.get("/readyz").status_code == 200
