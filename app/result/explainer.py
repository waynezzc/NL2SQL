from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.llm.client import LLMClient
from app.schemas.models import QueryPlan, QueryResult


PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "result_explainer.md"


def explain_result(
    question: str,
    sql: str,
    query_plan: QueryPlan,
    query_result: QueryResult,
    llm: LLMClient,
) -> str:
    metric = query_plan.metric or {}
    prompt = PROMPT_PATH.read_text(encoding="utf-8")
    replacements = {
        "question": question,
        "sql": sql,
        "metric_definition": json.dumps(metric, ensure_ascii=False, indent=2),
        "result_summary": _result_summary(query_result),
        "sample_rows_json": json.dumps(_sample_rows(query_result), ensure_ascii=False, indent=2),
    }
    for key, value in replacements.items():
        prompt = prompt.replace("{" + key + "}", value)
    return llm.chat([{"role": "user", "content": prompt}], temperature=0.1)


def _result_summary(result: QueryResult) -> str:
    return (
        f"columns={result.columns}; row_count={result.row_count}; "
        f"result_type={result.result_type}"
    )


def _sample_rows(result: QueryResult) -> list[dict[str, Any]]:
    sample = []
    for row in result.rows[:20]:
        sample.append(dict(zip(result.columns, row)))
    return sample
