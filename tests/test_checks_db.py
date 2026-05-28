"""Tests for Postgres and Redis checks.

Unit tests exercise the failure path against an unreachable host (no server
needed). Integration tests behind the `integration` marker hit real services
from docker-compose and are skipped by default.
"""

from __future__ import annotations

import os

import pytest

from deephealth.checks.postgres import PostgresCheck
from deephealth.checks.redis import RedisCheck

# ---- unit: failure paths (no server required) ----

async def test_postgres_unreachable_fails_fast():
    # Port 1 is reserved/closed; the connect will fail quickly.
    check = PostgresCheck("postgresql+asyncpg://u:p@127.0.0.1:1/db")
    res = await check.run()
    assert res.ok is False
    assert res.error
    await check.aclose()


async def test_redis_unreachable_fails():
    check = RedisCheck("redis://127.0.0.1:1/0", socket_timeout=0.5)
    res = await check.run()
    assert res.ok is False
    assert res.error
    await check.aclose()


def test_redis_default_is_noncritical():
    assert RedisCheck("redis://x").critical is False


def test_postgres_default_is_critical():
    assert PostgresCheck("postgresql+asyncpg://x").critical is True


# ---- integration: real services from docker-compose ----

PG_DSN = os.environ.get("TEST_POSTGRES_DSN")
REDIS_URL = os.environ.get("TEST_REDIS_URL")


@pytest.mark.integration
@pytest.mark.skipif(not PG_DSN, reason="TEST_POSTGRES_DSN not set")
async def test_postgres_real_ok():
    check = PostgresCheck(PG_DSN)
    res = await check.run()
    await check.aclose()
    assert res.ok is True, res.error


@pytest.mark.integration
@pytest.mark.skipif(not REDIS_URL, reason="TEST_REDIS_URL not set")
async def test_redis_real_ok():
    check = RedisCheck(REDIS_URL, critical=True)
    res = await check.run()
    await check.aclose()
    assert res.ok is True, res.error
