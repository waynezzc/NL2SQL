from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.config import METADATA_DIR


CORE_FILES = {
    "ddl/ddl_text": "ddl/sakila_core.sql",
    "metrics": "metrics.json",
    "dimensions": "dimensions.json",
    "enums": "enums.json",
    "joins": "joins.json",
    "sql_rules": "sql_rules.md",
    "permissions": "permissions.json",
}

OPTIONAL_FILES = {
    "table_catalog": "table_catalog.json",
    "synonyms": "synonyms.json",
    "sensitive_fields": "sensitive_fields.json",
    "sql_dialect": "sql_dialect.json",
    "query_examples": "query_examples.json",
}


@dataclass
class MetadataStore:
    ddl_text: str = ""
    table_catalog: list[dict[str, Any]] = field(default_factory=list)
    metrics: list[dict[str, Any]] = field(default_factory=list)
    dimensions: list[dict[str, Any]] = field(default_factory=list)
    enums: list[dict[str, Any]] = field(default_factory=list)
    joins: list[dict[str, Any]] = field(default_factory=list)
    synonyms: dict[str, Any] = field(default_factory=dict)
    permissions: dict[str, Any] = field(default_factory=dict)
    sensitive_fields: list[dict[str, Any]] = field(default_factory=list)
    sql_dialect: dict[str, Any] = field(default_factory=dict)
    sql_rules: str = ""
    query_examples: list[dict[str, Any]] = field(default_factory=list)


def load_metadata(metadata_dir: Path = METADATA_DIR) -> MetadataStore:
    store = MetadataStore()
    for attr, rel_path in {**CORE_FILES, **OPTIONAL_FILES}.items():
        path = metadata_dir / rel_path
        is_core = attr in CORE_FILES
        if not path.exists():
            level = "ERROR" if is_core else "WARN"
            print(f"[{level}] metadata file not found: {path}")
            if is_core:
                raise FileNotFoundError(f"Core metadata file not found: {path}")
            continue
        value = _read_file(path)
        target_attr = "ddl_text" if attr == "ddl/ddl_text" else attr
        setattr(store, target_attr, value)
    return store


def _read_file(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return json.loads(text)
    return text
