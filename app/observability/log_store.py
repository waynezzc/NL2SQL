from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from app.config import PROJECT_ROOT

logger = logging.getLogger(__name__)

TRACE_DIR = PROJECT_ROOT / "logs" / "traces"
TRACE_STEPS = {"query_understanding", "query_planning", "sql_generation"}


def save_trace(trace: dict) -> None:
    try:
        TRACE_DIR.mkdir(parents=True, exist_ok=True)
        trace_to_save = _filter_trace(trace)
        path = TRACE_DIR / f"{datetime.now().date().isoformat()}.jsonl"
        with path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(trace_to_save, ensure_ascii=False, default=str) + "\n")
    except Exception as exc:
        logger.warning("Failed to save trace: %s", exc)


def list_traces(limit: int = 50) -> list[dict]:
    try:
        traces = []
        for path in _trace_files_desc():
            with path.open("r", encoding="utf-8") as file:
                for line in file:
                    item = _parse_line(line)
                    if not item:
                        continue
                    traces.append(
                        {
                            "trace_id": item.get("trace_id"),
                            "question": item.get("question"),
                            "status": item.get("status"),
                            "created_at": item.get("created_at"),
                            "event_count": len(item.get("events", []) or []),
                        }
                    )
        traces.sort(key=lambda item: item.get("created_at") or "", reverse=True)
        return traces[: max(limit, 0)]
    except Exception as exc:
        logger.warning("Failed to list traces: %s", exc)
        return []


def get_trace(trace_id: str) -> dict | None:
    try:
        for path in _trace_files_desc():
            with path.open("r", encoding="utf-8") as file:
                for line in file:
                    item = _parse_line(line)
                    if item and item.get("trace_id") == trace_id:
                        return item
    except Exception as exc:
        logger.warning("Failed to get trace %s: %s", trace_id, exc)
    return None


def _filter_trace(trace: dict[str, Any]) -> dict[str, Any]:
    filtered = dict(trace)
    filtered["events"] = [
        event for event in (trace.get("events") or []) if event.get("step") in TRACE_STEPS
    ]
    return filtered


def _trace_files_desc() -> list[Path]:
    if not TRACE_DIR.exists():
        return []
    return sorted(TRACE_DIR.glob("*.jsonl"), reverse=True)


def _parse_line(line: str) -> dict | None:
    line = line.strip()
    if not line:
        return None
    try:
        return json.loads(line)
    except json.JSONDecodeError:
        return None
