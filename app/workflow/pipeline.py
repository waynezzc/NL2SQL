from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.llm.client import LLMClient, clean_json_text
from app.metadata.loader import load_metadata
from app.metadata.retriever import retrieve_context
from app.observability.log_store import save_trace
from app.observability.tracer import PipelineTracer
from app.result.explainer import explain_result
from app.result.formatter import format_query_result
from app.schemas.models import (
    FinalAnswer,
    GeneratedSQL,
    QueryPlan,
    QueryUnderstanding,
)
from app.sql.executor import execute_sql
from app.sql.validator import validate_sql


PROMPT_DIR = Path(__file__).resolve().parents[1] / "prompts"


def run_nl2sql(
    question: str,
    debug: bool = True,
    tracer: PipelineTracer | None = None,
) -> FinalAnswer:
    tracer = tracer or PipelineTracer()

    try:
        metadata_store = load_metadata()
        llm = LLMClient()

        understanding = _understand_question(question, llm, tracer)
        if debug:
            _debug("[1] Question Understanding", understanding.to_dict())
        if understanding.need_clarification:
            return _finalize_answer(
                tracer,
                FinalAnswer(
                    question=question,
                    understanding=understanding.to_dict(),
                    explanation=understanding.clarification_question,
                    error="need_clarification",
                ),
            )

        retrieved_context = retrieve_context(question, understanding, metadata_store)
        if debug:
            _debug("[2] Retrieved Context", _compact_retrieved_context(retrieved_context.to_dict()))

        query_plan = _plan_query(question, understanding, retrieved_context, llm, tracer)
        if debug:
            _debug("[3] Query Plan", query_plan.to_dict())
        if query_plan.need_clarification:
            return _finalize_answer(
                tracer,
                FinalAnswer(
                    question=question,
                    understanding=understanding.to_dict(),
                    retrieved_context=retrieved_context.to_dict(),
                    query_plan=query_plan.to_dict(),
                    explanation=query_plan.clarification_question,
                    error="need_clarification",
                ),
            )

        generated_sql = _generate_sql(question, query_plan, retrieved_context, llm, tracer)
        if debug:
            _debug("[4] Generated SQL", generated_sql.to_dict())

        validation = validate_sql(
            generated_sql.sql,
            permissions=retrieved_context.permissions,
            sensitive_fields=retrieved_context.sensitive_fields,
            joins=metadata_store.joins,
            query_plan=query_plan,
        )
        if debug:
            _debug("[5] Validation Result", validation.to_dict())
        if not validation.is_valid or not validation.final_sql:
            return _finalize_answer(
                tracer,
                FinalAnswer(
                    question=question,
                    understanding=understanding.to_dict(),
                    retrieved_context=retrieved_context.to_dict(),
                    query_plan=query_plan.to_dict(),
                    generated_sql=generated_sql.to_dict(),
                    validation=validation.to_dict(),
                    error="SQL validation failed",
                ),
            )

        columns, rows, _ = execute_sql(validation.final_sql)
        query_result = format_query_result(columns, rows, validation.final_sql, query_plan)
        if debug:
            _debug("[6] Query Result", query_result.to_dict())

        explanation = explain_result(question, validation.final_sql, query_plan, query_result, llm)
        if debug:
            _debug("[7] Explanation", explanation)

        return _finalize_answer(
            tracer,
            FinalAnswer(
                question=question,
                understanding=understanding.to_dict(),
                retrieved_context=retrieved_context.to_dict(),
                query_plan=query_plan.to_dict(),
                generated_sql=generated_sql.to_dict(),
                validation=validation.to_dict(),
                result=query_result.to_dict(),
                explanation=explanation,
                error=None,
            ),
        )
    except Exception as exc:
        return _finalize_answer(
            tracer,
            FinalAnswer(question=question, error=str(exc)),
        )


def _understand_question(
    question: str,
    llm: LLMClient,
    tracer: PipelineTracer,
) -> QueryUnderstanding:
    step = "query_understanding"
    prompt = _render_prompt("query_understanding.md", question=question)
    tracer.start_step(
        step,
        {
            "question": question,
            "prompt_summary": _truncate(prompt, 3000),
        },
    )
    raw_output = None
    try:
        raw_output, data = _chat_json_with_raw(llm, [{"role": "user", "content": prompt}], temperature=0.1)
        understanding = QueryUnderstanding(**data)
        tracer.end_step(step, {"raw_output": raw_output, "parsed_output": understanding.to_dict()})
        return understanding
    except Exception as exc:
        tracer.fail_step(step, exc, {"raw_output": raw_output})
        raise


def _plan_query(
    question: str,
    understanding: QueryUnderstanding,
    retrieved_context: Any,
    llm: LLMClient,
    tracer: PipelineTracer,
) -> QueryPlan:
    compact_context = _compact_retrieved_context(retrieved_context.to_dict())
    prompt = _render_prompt(
        "query_planner.md",
        question=question,
        understanding_json=json.dumps(understanding.to_dict(), ensure_ascii=False, indent=2),
        retrieved_context_json=json.dumps(compact_context, ensure_ascii=False, indent=2),
    )
    step = "query_planning"
    tracer.start_step(
        step,
        {
            "question": question,
            "understanding": understanding.to_dict(),
            "retrieved_context_summary": _context_trace_summary(compact_context),
            "prompt_summary": _truncate(prompt, 3000),
        },
    )
    raw_output = None
    try:
        raw_output, data = _chat_json_with_raw(llm, [{"role": "user", "content": prompt}], temperature=0.1)
        normalized_data = _normalize_query_plan_data(data, retrieved_context)
        query_plan = QueryPlan(**normalized_data)
        tracer.end_step(
            step,
            {
                "raw_output": raw_output,
                "parsed_output": query_plan.to_dict(),
            },
        )
        return query_plan
    except Exception as exc:
        tracer.fail_step(step, exc, {"raw_output": raw_output})
        raise


def _generate_sql(
    question: str,
    query_plan: QueryPlan,
    retrieved_context: Any,
    llm: LLMClient,
    tracer: PipelineTracer,
) -> GeneratedSQL:
    prompt = _render_prompt(
        "sql_generator.md",
        question=question,
        query_plan_json=json.dumps(query_plan.to_dict(), ensure_ascii=False, indent=2),
        relevant_ddl=retrieved_context.relevant_ddl,
        sql_rules=retrieved_context.sql_rules,
        sql_dialect_json=json.dumps(retrieved_context.sql_dialect, ensure_ascii=False, indent=2),
        examples_json=json.dumps(retrieved_context.relevant_examples, ensure_ascii=False, indent=2),
    )
    step = "sql_generation"
    tracer.start_step(
        step,
        {
            "question": question,
            "query_plan": query_plan.to_dict(),
            "context_summary": {
                "ddl": _truncate(retrieved_context.relevant_ddl, 3000),
                "sql_rules": _truncate(retrieved_context.sql_rules, 1500),
                "example_count": len(retrieved_context.relevant_examples or []),
            },
            "prompt_summary": _truncate(prompt, 3000),
        },
    )
    raw_output = None
    try:
        raw_output, data = _chat_json_with_raw(llm, [{"role": "user", "content": prompt}], temperature=0.1)
        generated_sql = GeneratedSQL(**data)
        tracer.end_step(
            step,
            {
                "raw_output": raw_output,
                "parsed_output": generated_sql.to_dict(),
            },
        )
        return generated_sql
    except Exception as exc:
        tracer.fail_step(step, exc, {"raw_output": raw_output})
        raise


def _read_prompt(filename: str) -> str:
    return (PROMPT_DIR / filename).read_text(encoding="utf-8")


def _render_prompt(filename: str, **values: str) -> str:
    text = _read_prompt(filename)
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    return text


def _debug(title: str, payload: Any) -> None:
    print(f"\n{title}")
    if isinstance(payload, str):
        print(payload)
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))


def _chat_json_with_raw(
    llm: LLMClient,
    messages: list[dict],
    temperature: float = 0.1,
) -> tuple[str, dict[str, Any]]:
    raw_output = llm.chat(messages, temperature=temperature)
    cleaned = clean_json_text(raw_output)
    try:
        return raw_output, json.loads(cleaned)
    except json.JSONDecodeError as exc:
        print("[LLM JSON ERROR] Failed to parse model output as JSON.")
        print(cleaned)
        raise ValueError(f"Invalid JSON from LLM: {exc}") from exc


def _finalize_answer(tracer: PipelineTracer, answer: FinalAnswer) -> FinalAnswer:
    trace = tracer.to_dict()
    answer.trace_id = tracer.trace_id
    answer.trace = trace
    save_trace(
        {
            "trace_id": tracer.trace_id,
            "question": answer.question,
            "status": "failed" if answer.error else "success",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "events": trace.get("events", []),
        }
    )
    return answer


def _compact_retrieved_context(context: dict[str, Any]) -> dict[str, Any]:
    compact = dict(context)
    compact["relevant_ddl"] = _truncate(compact.get("relevant_ddl", ""), 12000)
    compact["sql_rules"] = _truncate(compact.get("sql_rules", ""), 6000)
    return compact


def _context_trace_summary(context: dict[str, Any]) -> dict[str, Any]:
    return {
        "matched_metrics": [item.get("name") for item in context.get("matched_metrics", [])],
        "matched_dimensions": [item.get("name") for item in context.get("matched_dimensions", [])],
        "matched_enums": context.get("matched_enums", []),
        "required_tables": context.get("required_tables", []),
        "join_path_count": len(context.get("join_paths", []) or []),
        "example_count": len(context.get("relevant_examples", []) or []),
    }


def _normalize_query_plan_data(data: dict[str, Any], retrieved_context: Any) -> dict[str, Any]:
    normalized = dict(data)
    context = retrieved_context.to_dict() if hasattr(retrieved_context, "to_dict") else dict(retrieved_context)
    metrics = context.get("matched_metrics", []) or []
    dimensions = context.get("matched_dimensions", []) or []

    normalized["metric"] = _normalize_catalog_item(normalized.get("metric"), metrics)
    normalized["dimensions"] = [
        _normalize_catalog_item(item, dimensions)
        for item in _as_list(normalized.get("dimensions"))
    ]
    return normalized


def _normalize_catalog_item(item: Any, candidates: list[dict[str, Any]]) -> Any:
    if item is None or isinstance(item, dict):
        return item
    if not isinstance(item, str):
        return item

    item_key = _normalize_match_key(item)
    for candidate in candidates:
        candidate_values = [
            candidate.get("name"),
            candidate.get("formula"),
            candidate.get("expression"),
            candidate.get("column"),
            *(candidate.get("aliases", []) or []),
        ]
        if item_key in {_normalize_match_key(value) for value in candidate_values if value}:
            return candidate
    return {"name": item}


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _normalize_match_key(value: Any) -> str:
    return str(value).strip().lower().replace(" ", "").replace("_match_score", "")


def _truncate(text: str, max_chars: int) -> str:
    if not text or len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n...<truncated>..."
