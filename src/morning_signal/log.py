"""Structured JSON-lines logging with per-stage timings.

Never pass profile content or personalized LLM output to these functions.
"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

_timings: dict[str, float] = {}


def log(event: str, level: str = "info", **fields: Any) -> None:
    record = {
        "ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
        "level": level,
        "event": event,
        **fields,
    }
    print(json.dumps(record, default=str, ensure_ascii=False), file=sys.stderr, flush=True)


@contextmanager
def stage(name: str) -> Iterator[None]:
    """Time a pipeline stage and log its start/end."""
    log("stage_start", stage=name)
    start = time.perf_counter()
    ok = False
    try:
        yield
        ok = True
    finally:
        elapsed = round(time.perf_counter() - start, 3)
        _timings[name] = elapsed
        log("stage_end", stage=name, seconds=elapsed, ok=ok, level="info" if ok else "error")


def timings() -> dict[str, float]:
    return dict(_timings)


def reset_timings() -> None:
    _timings.clear()
