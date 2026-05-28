"""Shared timing helper so every check reports latency consistently."""

from __future__ import annotations

import time
from contextlib import contextmanager


@contextmanager
def measure():
    """Yields a callable returning elapsed milliseconds since entry.

        with measure() as elapsed_ms:
            ...
        latency = elapsed_ms()
    """
    start = time.perf_counter()
    yield lambda: int((time.perf_counter() - start) * 1000)
