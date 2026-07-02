from __future__ import annotations

import re
from typing import Any

import sqlglot
from sqlglot import exp

from app.schemas.models import QueryPlan, ValidationResult


FORBIDDEN_EXPRESSIONS = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Alter,
    exp.Create,
    exp.TruncateTable,
)


def validate_sql(
    sql: str,
    permissions: dict[str, Any],
    sensitive_fields: list[dict[str, Any]],
    joins: list[dict[str, Any]],
    query_plan: QueryPlan | None = None,
) -> ValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    raw_sql = sql.strip()

    if _has_sql_comment(raw_sql):
        errors.append("SQL contains comments, which are not allowed.")
    if not raw_sql:
        errors.append("SQL is empty.")
    if errors:
        return ValidationResult(is_valid=False, errors=errors, warnings=warnings)

    try:
        expressions = sqlglot.parse(raw_sql, read="mysql")
    except Exception as exc:
        return ValidationResult(is_valid=False, errors=[f"SQL parse failed: {exc}"], warnings=warnings)

    if len(expressions) != 1:
        errors.append("Only one SQL statement is allowed.")
    expression = expressions[0]

    if any(isinstance(node, FORBIDDEN_EXPRESSIONS) for node in expression.walk()):
        errors.append("Only SELECT / WITH SELECT is allowed; write operations are forbidden.")
    if not isinstance(expression, (exp.Select, exp.Union)) and not expression.find(exp.Select):
        errors.append("SQL must be a SELECT or WITH SELECT query.")
    if expression.find(exp.Star):
        errors.append("SELECT * is forbidden.")

    role = _default_role(permissions)
    allowed_tables = set(role.get("allowed_tables", []))
    denied_tables = set(role.get("denied_tables", []))
    denied_columns = set(role.get("denied_columns", []))
    denied_columns.update(
        f"{item.get('table')}.{item.get('column')}"
        for item in sensitive_fields
        if item.get("table") and item.get("column")
    )
    aliases = _table_aliases(expression)

    tables = {table.name for table in expression.find_all(exp.Table)}
    for table in sorted(tables):
        if table in denied_tables:
            errors.append(f"Table {table} is denied by permissions.")
        if allowed_tables and table not in allowed_tables:
            errors.append(f"Table {table} is not in allowed_tables.")

    for column in expression.find_all(exp.Column):
        full_name = _column_full_name(column, aliases)
        if full_name in denied_columns:
            errors.append(f"Column {full_name} is sensitive or denied.")

    errors.extend(_validate_join_whitelist(expression, joins, aliases))

    result_type = query_plan.result_type if query_plan else None
    is_detail = result_type == "detail_table"
    has_limit = expression.args.get("limit") is not None
    is_aggregate = _is_aggregate(expression)
    final_sql = raw_sql.rstrip(";")

    if is_detail and not has_limit:
        errors.append("Detail query must include LIMIT.")
    elif not is_aggregate and not has_limit:
        final_sql = f"{final_sql} LIMIT 200"
        warnings.append("Non-aggregate query had no LIMIT; appended LIMIT 200.")

    if errors:
        return ValidationResult(is_valid=False, errors=errors, warnings=warnings)
    return ValidationResult(is_valid=True, errors=[], warnings=warnings, final_sql=final_sql)


def _default_role(permissions: dict[str, Any]) -> dict[str, Any]:
    default = permissions.get("default_role")
    roles = permissions.get("roles", [])
    for role in roles:
        if role.get("role") == default:
            return role
    return roles[0] if roles else {}


def _has_sql_comment(sql: str) -> bool:
    return bool(re.search(r"(--|#|/\*)", sql))


def _table_aliases(expression: exp.Expression) -> dict[str, str]:
    aliases = {}
    for table in expression.find_all(exp.Table):
        aliases[table.name] = table.name
        alias = table.alias
        if alias:
            aliases[alias] = table.name
    return aliases


def _column_full_name(column: exp.Column, aliases: dict[str, str]) -> str:
    table = aliases.get(column.table, column.table)
    name = column.name
    return f"{table}.{name}" if table else name


def _is_aggregate(expression: exp.Expression) -> bool:
    aggregate_nodes = (exp.Sum, exp.Count, exp.Avg, exp.Min, exp.Max)
    return any(isinstance(node, aggregate_nodes) for node in expression.walk()) or bool(expression.args.get("group"))


def _validate_join_whitelist(
    expression: exp.Expression,
    joins: list[dict[str, Any]],
    aliases: dict[str, str],
) -> list[str]:
    errors: list[str] = []
    whitelist = set()
    for join in joins:
        left = (join.get("left_table"), join.get("left_key"), join.get("right_table"), join.get("right_key"))
        right = (join.get("right_table"), join.get("right_key"), join.get("left_table"), join.get("left_key"))
        whitelist.add(left)
        whitelist.add(right)

    for join in expression.find_all(exp.Join):
        on_expr = join.args.get("on")
        if on_expr is None:
            errors.append("JOIN without ON condition is not allowed.")
            continue
        eq_pairs = list(on_expr.find_all(exp.EQ))
        if not eq_pairs:
            errors.append("JOIN condition must contain equality between whitelisted keys.")
            continue
        for eq in eq_pairs:
            left, right = eq.left, eq.right
            if not isinstance(left, exp.Column) or not isinstance(right, exp.Column):
                continue
            left_table = aliases.get(left.table, left.table)
            right_table = aliases.get(right.table, right.table)
            pair = (left_table, left.name, right_table, right.name)
            if pair not in whitelist:
                errors.append(
                    "JOIN is not in whitelist: "
                    f"{left_table}.{left.name} = {right_table}.{right.name}"
                )
    return errors
