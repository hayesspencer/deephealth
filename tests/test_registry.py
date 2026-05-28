"""Tests for the Registry — the parallel-run + timeout + classification core."""

from __future__ import annotations

import asyncio
import time

from deephealth import Registry
from tests._fakes import FakeCheck


async def test_empty_registry_is_ready():
    report = await Registry().run()
    assert report.ready is True
    assert report.degraded is False
    assert report.results == []


async def test_all_ok_is_ready_not_degraded():
    reg = Registry()
    reg.register(FakeCheck("a"))
    reg.register(FakeCheck("b", critical=False))
    report = await reg.run()
    assert report.ready is True
    assert report.degraded is False
    assert all(r.ok for r in report.results)


async def test_critical_failure_makes_unready():
    reg = Registry()
    reg.register(FakeCheck("db", critical=True, behavior="fail"))
    report = await reg.run()
    assert report.ready is False
    assert report.degraded is False
    assert report.to_dict()["status"] == "unready"


async def test_noncritical_failure_is_degraded_but_ready():
    reg = Registry()
    reg.register(FakeCheck("db", critical=True, behavior="ok"))
    reg.register(FakeCheck("cache", critical=False, behavior="fail"))
    report = await reg.run()
    assert report.ready is True
    assert report.degraded is True
    assert report.to_dict()["status"] == "degraded"


async def test_raising_check_is_caught_not_propagated():
    reg = Registry()
    reg.register(FakeCheck("explodes", critical=True, behavior="raise"))
    report = await reg.run()  # must not raise
    assert report.ready is False
    result = report.results[0]
    assert result.ok is False
    assert "RuntimeError" in result.error


async def test_per_check_timeout_fires():
    reg = Registry()
    reg.register(FakeCheck("slow", critical=True, behavior="sleep:5"), timeout_seconds=0.1)
    report = await reg.run()
    assert report.ready is False
    result = report.results[0]
    assert result.timed_out is True
    assert "timeout" in result.error


async def test_checks_run_in_parallel_not_serial():
    # Three checks each sleeping 0.3s. Serial would be ~0.9s; parallel ~0.3s.
    reg = Registry(default_timeout_seconds=2.0)
    for i in range(3):
        reg.register(FakeCheck(f"c{i}", behavior="sleep:0.3"))
    start = time.perf_counter()
    report = await reg.run()
    elapsed = time.perf_counter() - start
    assert report.ready is True
    assert elapsed < 0.7, f"expected parallel (~0.3s), took {elapsed:.2f}s"


async def test_one_slow_check_does_not_delay_others_past_its_timeout():
    reg = Registry()
    reg.register(FakeCheck("fast", behavior="ok"))
    reg.register(FakeCheck("hang", behavior="sleep:10"), timeout_seconds=0.2)
    start = time.perf_counter()
    report = await reg.run()
    elapsed = time.perf_counter() - start
    # Bounded by the slow check's timeout (0.2s), not its 10s sleep.
    assert elapsed < 0.6, f"readyz should be bounded by timeout, took {elapsed:.2f}s"
    assert report.ready is False  # hang is critical by default


async def test_register_replaces_same_name():
    reg = Registry()
    reg.register(FakeCheck("dup", behavior="fail"))
    reg.register(FakeCheck("dup", behavior="ok"))
    assert reg.names() == ["dup"]
    report = await reg.run()
    assert report.ready is True


async def test_to_dict_shape():
    reg = Registry()
    reg.register(FakeCheck("db"))
    d = (await reg.run()).to_dict()
    assert set(d.keys()) == {"status", "ready", "degraded", "checks"}
    assert set(d["checks"][0].keys()) == {"name", "ok", "latency_ms", "error", "timed_out"}


def test_register_rejects_empty_name():
    reg = Registry()
    try:
        reg.register(FakeCheck(""))
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError on empty name")


async def test_concurrent_smoke():
    # Sanity: run the registry many times concurrently to flush out shared-state bugs.
    reg = Registry()
    reg.register(FakeCheck("a"))
    reports = await asyncio.gather(*[reg.run() for _ in range(20)])
    assert all(r.ready for r in reports)
