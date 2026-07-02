from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from app.config import EVALS_DIR
from app.llm.client import LLMClient
from app.metadata.loader import load_metadata
from app.metadata.retriever import retrieve_context
from app.observability.tracer import PipelineTracer
from app.schemas.models import GeneratedSQL, QueryPlan, QueryUnderstanding
from app.sql.executor import execute_sql
from app.sql.validator import validate_sql
from app.workflow.pipeline import _generate_sql, _plan_query, _understand_question


def main() -> None:
    cases_path = EVALS_DIR / "golden_questions.json"
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    metadata_store = load_metadata()
    llm = LLMClient()
    execute = os.getenv("EVAL_EXECUTE_SQL", "false").lower() == "true"

    failures = []
    for case in cases:
        case_id = case.get("id", "<unknown>")
        question = case["question"]
        tracer = PipelineTracer(trace_id=f"eval-{case_id}")
        try:
            understanding = _understand_question(question, llm, tracer)
            retrieved_context = retrieve_context(question, understanding, metadata_store)
            query_plan = _plan_query(question, understanding, retrieved_context, llm, tracer)
            generated_sql = _generate_sql(question, query_plan, retrieved_context, llm, tracer)
            validation = validate_sql(
                generated_sql.sql,
                permissions=retrieved_context.permissions,
                sensitive_fields=retrieved_context.sensitive_fields,
                joins=metadata_store.joins,
                query_plan=query_plan,
            )
            reasons = _check_case(case, query_plan, generated_sql, validation)
            if validation.is_valid and validation.final_sql and execute:
                execute_sql(validation.final_sql)
            if reasons:
                failures.append((case_id, question, reasons))
            print(f"[{case_id}] {'PASS' if not reasons else 'FAIL'}")
        except Exception as exc:
            failures.append((case_id, question, [str(exc)]))
            print(f"[{case_id}] ERROR: {exc}")

    total = len(cases)
    failed = len(failures)
    print("\n评估结果")
    print(f"总 case 数: {total}")
    print(f"通过数: {total - failed}")
    print(f"失败数: {failed}")
    for case_id, question, reasons in failures:
        print(f"\n[{case_id}] {question}")
        for reason in reasons:
            print(f"- {reason}")
    if failed:
        sys.exit(1)


def _check_case(
    case: dict,
    query_plan: QueryPlan,
    generated_sql: GeneratedSQL,
    validation,
) -> list[str]:
    reasons = []
    sql = validation.final_sql or generated_sql.sql or ""
    sql_lower = sql.lower()
    if not generated_sql.sql:
        reasons.append("SQL not generated.")
    if not validation.is_valid:
        reasons.append(f"SQL validation failed: {validation.errors}")
    for table in case.get("expected_tables", []):
        plan_tables = set(query_plan.tables or [])
        if table.lower() not in sql_lower and table not in plan_tables:
            reasons.append(f"Missing expected table: {table}")
    for column in case.get("expected_columns", []):
        if column.lower() not in sql_lower:
            reasons.append(f"Missing expected column: {column}")
    compact_sql = " ".join(sql.split())
    for pattern in case.get("expected_sql_patterns", []):
        if pattern.lower() not in compact_sql.lower():
            reasons.append(f"Missing expected SQL pattern: {pattern}")
    return reasons


if __name__ == "__main__":
    main()
