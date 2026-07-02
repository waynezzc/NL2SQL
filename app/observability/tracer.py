from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


class PipelineTracer:
    def __init__(self, trace_id: str | None = None):
        self.trace_id = trace_id or uuid.uuid4().hex
        self._events: list[dict[str, Any]] = []
        self._active_steps: dict[str, dict[str, Any]] = {}

    def start_step(self, step: str, input_data: dict | str | None = None):
        try:
            self._active_steps[step] = {
                "trace_id": self.trace_id,
                "step": step,
                "status": "running",
                "input": _safe_jsonable(input_data),
                "output": None,
                "error": None,
                "start_time": _now_iso(),
                "end_time": None,
                "latency_ms": None,
            }
        except Exception as exc:
            logger.warning("Failed to start trace step %s: %s", step, exc)

    def end_step(self, step: str, output_data: dict | str | None = None):
        try:
            event = self._active_steps.pop(step, None) or self._new_orphan_event(step)
            event["status"] = "success"
            event["output"] = _safe_jsonable(output_data)
            self._finish_event(event)
            self._events.append(event)
        except Exception as exc:
            logger.warning("Failed to end trace step %s: %s", step, exc)

    def fail_step(
        self,
        step: str,
        error: Exception | str,
        output_data: dict | str | None = None,
    ):
        try:
            event = self._active_steps.pop(step, None) or self._new_orphan_event(step)
            event["status"] = "failed"
            event["output"] = _safe_jsonable(output_data)
            event["error"] = str(error)
            self._finish_event(event)
            self._events.append(event)
        except Exception as exc:
            logger.warning("Failed to mark trace step %s failed: %s", step, exc)

    def to_dict(self) -> dict:
        return {
            "trace_id": self.trace_id,
            "events": self.get_events(),
        }

    def get_events(self) -> list[dict]:
        return [_safe_jsonable(event) for event in self._events]

    def _new_orphan_event(self, step: str) -> dict[str, Any]:
        now = _now_iso()
        return {
            "trace_id": self.trace_id,
            "step": step,
            "status": "running",
            "input": None,
            "output": None,
            "error": None,
            "start_time": now,
            "end_time": None,
            "latency_ms": None,
        }

    def _finish_event(self, event: dict[str, Any]) -> None:
        event["end_time"] = _now_iso()
        event["latency_ms"] = _latency_ms(event.get("start_time"), event["end_time"])


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _latency_ms(start_time: str | None, end_time: str | None) -> int | None:
    if not start_time or not end_time:
        return None
    try:
        start = datetime.fromisoformat(start_time)
        end = datetime.fromisoformat(end_time)
        return int((end - start).total_seconds() * 1000)
    except Exception:
        return None


def _safe_jsonable(value: Any) -> Any:
    try:
        if hasattr(value, "to_dict"):
            value = value.to_dict()
        elif hasattr(value, "model_dump"):
            value = value.model_dump()
        elif hasattr(value, "dict"):
            value = value.dict()
        json.dumps(value, ensure_ascii=False, default=str)
        return value
    except Exception:
        try:
            return str(value)
        except Exception:
            return "<unserializable>"
