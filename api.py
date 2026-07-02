from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel

from app.observability.log_store import get_trace, list_traces
from app.workflow.pipeline import run_nl2sql

app = FastAPI(title="Sakila NL2SQL API")


class QueryRequest(BaseModel):
    question: str
    debug: bool = False


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/query")
def query(req: QueryRequest) -> dict[str, Any]:
    try:
        answer = run_nl2sql(question=req.question, debug=req.debug)
        return _answer_to_response(answer)
    except Exception as exc:
        return {
            "trace_id": None,
            "question": req.question,
            "sql": None,
            "columns": [],
            "rows": [],
            "row_count": 0,
            "result_type": None,
            "explanation": None,
            "validation": {},
            "query_plan": {},
            "trace": {"trace_id": None, "events": []},
            "error": str(exc),
        }


@app.get("/traces")
def traces(limit: int = 20) -> list[dict]:
    return list_traces(limit=limit)


@app.get("/traces/{trace_id}")
def trace_detail(trace_id: str) -> dict[str, Any] | None:
    return get_trace(trace_id)


def _answer_to_response(answer: Any) -> dict[str, Any]:
    result = answer.result or {}
    validation = answer.validation or {}
    generated_sql = answer.generated_sql or {}
    trace = answer.trace or {"trace_id": answer.trace_id, "events": []}
    return {
        "trace_id": answer.trace_id,
        "question": answer.question,
        "sql": validation.get("final_sql") or generated_sql.get("sql"),
        "columns": result.get("columns", []),
        "rows": result.get("rows", []),
        "row_count": result.get("row_count", 0),
        "result_type": result.get("result_type") or answer.query_plan.get("result_type"),
        "explanation": answer.explanation,
        "validation": validation,
        "query_plan": answer.query_plan or {},
        "trace": trace,
        "error": answer.error,
    }
