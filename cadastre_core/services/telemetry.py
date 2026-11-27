"""Lightweight pipeline telemetry.

Records per-stage wall-clock timings to ``data/telemetry.jsonl`` and returns
them for display, so "full AI analysis" on a district reports where the time
actually goes. Structured one-json-per-line keeps it log-shipper friendly.
"""

from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager
from typing import Any, Dict, Iterator, List

_LOG_PATH = os.environ.get("CADASTREAI_TELEMETRY", os.path.join("data", "telemetry.jsonl"))


@contextmanager
def timed(stage: str, **labels: Any) -> Iterator[Dict[str, Any]]:
    """Record one stage's duration; the yielded dict receives the elapsed ms."""
    record: Dict[str, Any] = {"stage": stage, **labels}
    start = time.perf_counter()
    try:
        yield record
    finally:
        record["ms"] = round((time.perf_counter() - start) * 1000.0, 1)
        _append(record)


def _append(record: Dict[str, Any]) -> None:
    record["ts"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    try:
        os.makedirs(os.path.dirname(_LOG_PATH) or ".", exist_ok=True)
        with open(_LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, default=str) + "\n")
    except OSError:
        pass  # telemetry must never break the pipeline


def recent(limit: int = 12) -> List[Dict[str, Any]]:
    """Read the most recent telemetry records (newest first) using a bounded tail read."""
    if limit <= 0:
        return []
    try:
        with open(_LOG_PATH, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            if size == 0:
                return []
            # Read up to the last 64KB (sufficient for dozens of JSONL records)
            read_size = min(size, max(65536, limit * 2048))
            fh.seek(size - read_size)
            chunk = fh.read(read_size).decode("utf-8", errors="replace")
            lines = chunk.splitlines()
            if read_size < size and lines:
                lines = lines[1:]  # Drop potentially partial first line
    except OSError:
        return []
    out: List[Dict[str, Any]] = []
    for line in reversed(lines):
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
        if len(out) >= limit:
            break
    return out
