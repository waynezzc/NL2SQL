from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CompatModel(BaseModel):
    def to_dict(self) -> dict[str, Any]:
        if hasattr(self, "model_dump"):
            return self.model_dump()
        return self.dict()


class QueryUnderstanding(CompatModel):
    intent: str = ""
    metric_mentions: list[str] = Field(default_factory=list)
    dimension_mentions: list[str] = Field(default_factory=list)
    filter_mentions: list[dict[str, Any]] = Field(default_factory=list)
    time_mentions: list[str] = Field(default_factory=list)
    sort: dict[str, Any] | None = None
    limit: int | None = None
    result_type: str | None = None
    need_clarification: bool = False
    clarification_question: str | None = None


class RetrievedContext(CompatModel):
    matched_metrics: list[dict[str, Any]] = Field(default_factory=list)
    matched_dimensions: list[dict[str, Any]] = Field(default_factory=list)
    matched_enums: list[dict[str, Any]] = Field(default_factory=list)
    required_tables: list[str] = Field(default_factory=list)
    join_paths: list[dict[str, Any]] = Field(default_factory=list)
    relevant_ddl: str = ""
    relevant_examples: list[dict[str, Any]] = Field(default_factory=list)
    sql_rules: str = ""
    permissions: dict[str, Any] = Field(default_factory=dict)
    sensitive_fields: list[dict[str, Any]] = Field(default_factory=list)
    sql_dialect: dict[str, Any] = Field(default_factory=dict)


class QueryPlan(CompatModel):
    query_type: str = ""
    metric: dict[str, Any] | None = None
    dimensions: list[dict[str, Any]] = Field(default_factory=list)
    filters: list[dict[str, Any]] = Field(default_factory=list)
    time_range: dict[str, Any] | None = None
    tables: list[str] = Field(default_factory=list)
    joins: list[dict[str, Any]] = Field(default_factory=list)
    group_by: list[str] = Field(default_factory=list)
    order_by: list[dict[str, Any]] = Field(default_factory=list)
    limit: int | None = None
    result_type: str = ""
    need_clarification: bool = False
    clarification_question: str | None = None


class GeneratedSQL(CompatModel):
    sql: str = ""
    explanation: str = ""
    confidence: float = 0.0


class ValidationResult(CompatModel):
    is_valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    final_sql: str | None = None


class QueryResult(CompatModel):
    columns: list[str] = Field(default_factory=list)
    rows: list[list[Any]] = Field(default_factory=list)
    row_count: int = 0
    result_type: str = ""
    sql: str = ""


class FinalAnswer(CompatModel):
    question: str
    understanding: dict[str, Any] = Field(default_factory=dict)
    retrieved_context: dict[str, Any] = Field(default_factory=dict)
    query_plan: dict[str, Any] = Field(default_factory=dict)
    generated_sql: dict[str, Any] = Field(default_factory=dict)
    validation: dict[str, Any] = Field(default_factory=dict)
    result: dict[str, Any] | None = None
    explanation: str | None = None
    error: str | None = None
    trace_id: str | None = None
    trace: dict[str, Any] | None = None
