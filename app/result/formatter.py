from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.schemas.models import QueryPlan, QueryResult


def format_query_result(
    columns: list[str],
    rows: list[list[Any]],
    sql: str,
    query_plan: QueryPlan,
) -> QueryResult:
    result_type = query_plan.result_type or infer_result_type(columns, rows, query_plan)
    normalized_rows = [[_json_safe(value) for value in row] for row in rows]
    return QueryResult(
        columns=columns,
        rows=normalized_rows,
        row_count=len(rows),
        result_type=result_type,
        sql=sql,
    )


def infer_result_type(columns: list[str], rows: list[list[Any]], query_plan: QueryPlan | None = None) -> str:
    if len(columns) == 1 and len(rows) <= 1:
        return "single_value"
    if query_plan and query_plan.order_by and query_plan.limit:
        return "topn"
    if len(columns) >= 2 and rows and _looks_like_time(rows[0][0]) and _looks_numeric(rows[0][1]):
        return "time_series"
    if 2 <= len(columns) <= 3 and rows:
        return "grouped_table"
    return "detail_table"


def _looks_like_time(value: Any) -> bool:
    if isinstance(value, (date, datetime)):
        return True
    text = str(value)
    return bool(len(text) >= 7 and text[4:5] in {"-", "/"} and text[:4].isdigit())


def _looks_numeric(value: Any) -> bool:
    return isinstance(value, (int, float, Decimal))


def _json_safe(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value
