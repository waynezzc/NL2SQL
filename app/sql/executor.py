from __future__ import annotations

from typing import Any

import pymysql

from app import config


def execute_sql(sql: str, max_rows: int = 1000) -> tuple[list[str], list[list[Any]], int]:
    limited_sql = _ensure_max_limit(sql, max_rows)
    try:
        connection = pymysql.connect(
            host=config.MYSQL_HOST,
            port=config.MYSQL_PORT,
            user=config.MYSQL_USER,
            password=config.MYSQL_PASSWORD,
            database=config.MYSQL_DATABASE,
            charset="utf8mb4",
            cursorclass=pymysql.cursors.Cursor,
            read_timeout=15,
            write_timeout=15,
        )
        try:
            with connection.cursor() as cursor:
                cursor.execute(limited_sql)
                columns = [desc[0] for desc in cursor.description or []]
                rows = [list(row) for row in cursor.fetchmany(max_rows)]
                return columns, rows, len(rows)
        finally:
            connection.close()
    except Exception as exc:
        raise RuntimeError(f"MySQL execution failed: {exc}") from exc


def _ensure_max_limit(sql: str, max_rows: int) -> str:
    stripped = sql.strip().rstrip(";")
    if " limit " in f" {stripped.lower()} ":
        return stripped
    return f"{stripped} LIMIT {max_rows}"
