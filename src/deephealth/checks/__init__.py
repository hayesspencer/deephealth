"""Built-in checks.

Each check is importable from its own module so the optional dependency
(asyncpg, redis, httpx) is only required if you actually use that check:

    from deephealth.checks.postgres import PostgresCheck
    from deephealth.checks.redis import RedisCheck
    from deephealth.checks.http import HTTPCheck
    from deephealth.checks.disk import DiskCheck
    from deephealth.checks.memory import MemoryCheck
"""
