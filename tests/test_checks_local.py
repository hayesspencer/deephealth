"""Unit tests for checks that don't need external services (disk, memory, http)."""

from __future__ import annotations

import httpx
import pytest

from deephealth.checks import disk, memory
from deephealth.checks.disk import DiskCheck
from deephealth.checks.http import HTTPCheck
from deephealth.checks.memory import MemoryCheck

# ---- disk ----

async def test_disk_ok_when_plenty_free(monkeypatch):
    from collections import namedtuple

    Usage = namedtuple("Usage", ["total", "used", "free"])
    monkeypatch.setattr(disk.shutil, "disk_usage", lambda p: Usage(100, 10, 90))
    res = await DiskCheck(min_free_pct=10).run()
    assert res.ok is True


async def test_disk_fails_below_threshold(monkeypatch):
    from collections import namedtuple

    Usage = namedtuple("Usage", ["total", "used", "free"])
    monkeypatch.setattr(disk.shutil, "disk_usage", lambda p: Usage(100, 95, 5))
    res = await DiskCheck(min_free_pct=10).run()
    assert res.ok is False
    assert "free 5.0%" in res.error


async def test_disk_handles_oserror(monkeypatch):
    def boom(p):
        raise OSError("no such path")

    monkeypatch.setattr(disk.shutil, "disk_usage", boom)
    res = await DiskCheck(path="/nope").run()
    assert res.ok is False
    assert "OSError" in res.error


# ---- memory ----

async def test_memory_ok_when_source_unavailable(monkeypatch):
    monkeypatch.setattr(memory, "_cgroup_free_pct", lambda: None)
    monkeypatch.setattr(memory, "_meminfo_free_pct", lambda: None)
    res = await MemoryCheck().run()
    assert res.ok is True
    assert "unavailable" in res.error


async def test_memory_fails_below_threshold(monkeypatch):
    monkeypatch.setattr(memory, "_cgroup_free_pct", lambda: 2.0)
    res = await MemoryCheck(min_free_pct=5.0).run()
    assert res.ok is False


async def test_memory_ok_above_threshold(monkeypatch):
    monkeypatch.setattr(memory, "_cgroup_free_pct", lambda: None)
    monkeypatch.setattr(memory, "_meminfo_free_pct", lambda: 60.0)
    res = await MemoryCheck(min_free_pct=5.0).run()
    assert res.ok is True


# ---- http ----

@pytest.fixture
def patch_httpx(monkeypatch):
    """Replace httpx.AsyncClient with one backed by a MockTransport."""

    def _install(handler):
        transport = httpx.MockTransport(handler)
        real_init = httpx.AsyncClient.__init__

        def patched_init(self, *args, **kwargs):
            kwargs["transport"] = transport
            real_init(self, *args, **kwargs)

        monkeypatch.setattr(httpx.AsyncClient, "__init__", patched_init)

    return _install


async def test_http_ok_on_200(patch_httpx):
    patch_httpx(lambda req: httpx.Response(200, json={"ok": True}))
    res = await HTTPCheck("http://downstream.test/health").run()
    assert res.ok is True


async def test_http_fails_on_500(patch_httpx):
    patch_httpx(lambda req: httpx.Response(500))
    res = await HTTPCheck("http://downstream.test/health").run()
    assert res.ok is False
    assert "500" in res.error


async def test_http_custom_accept(patch_httpx):
    patch_httpx(lambda req: httpx.Response(204))
    res = await HTTPCheck("http://downstream.test/health", accept=(200, 204)).run()
    assert res.ok is True


async def test_http_connection_error_is_caught(patch_httpx):
    def boom(req):
        raise httpx.ConnectError("refused")

    patch_httpx(boom)
    res = await HTTPCheck("http://downstream.test/health").run()
    assert res.ok is False
    assert "ConnectError" in res.error
