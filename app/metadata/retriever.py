from __future__ import annotations

import re
from collections import deque
from typing import Any

try:
    from rapidfuzz import fuzz
except ModuleNotFoundError:
    from difflib import SequenceMatcher

    class _FuzzFallback:
        @staticmethod
        def partial_ratio(left: str, right: str) -> int:
            if not left or not right:
                return 0
            if left in right or right in left:
                return 100
            return int(SequenceMatcher(None, left, right).ratio() * 100)

    fuzz = _FuzzFallback()

from app.metadata.loader import MetadataStore
from app.schemas.models import QueryUnderstanding, RetrievedContext


KEYWORD_METRIC_HINTS = [
    (["总收入", "收入", "营收", "revenue"], ["SUM(payment.amount)"]),
    (["付款", "付费客户", "paying customers"], ["COUNT(DISTINCT payment.customer_id)"]),
    (["租赁次数", "租赁数", "rental count"], ["COUNT(rental.rental_id)"]),
    (["未归还", "未还", "outstanding"], ["return_date IS NULL", "return_date"]),
    (["活跃客户", "active customers"], ["customer.active = 1"]),
    (["电影有多少", "电影数", "影片有多少", "film count"], ["COUNT(film.film_id)"]),
]

KEYWORD_DIMENSION_HINTS = [
    (["月份", "月", "趋势", "month"], ["DATE_FORMAT"]),
    (["电影类型", "影片分类", "分类", "类型", "category", "genre"], ["category.name"]),
    (["分级", "评级", "PG13", "PG-13", "rating"], ["film.rating"]),
    (["门店", "store"], ["store.store_id", "customer.store_id"]),
    (["国家", "country"], ["country.country"]),
    (["客户", "customer"], ["customer.customer_id"]),
    (["最近", "付款记录", "payment records"], ["payment.payment_id"]),
]


def retrieve_context(
    user_question: str,
    understanding: QueryUnderstanding,
    metadata_store: MetadataStore,
) -> RetrievedContext:
    query_terms = _expanded_terms(user_question, understanding, metadata_store.synonyms)
    matched_metrics = _match_items(query_terms, metadata_store.metrics, "metric", user_question)
    matched_dimensions = _match_items(query_terms, metadata_store.dimensions, "dimension", user_question)
    matched_enums = _match_enums(user_question, query_terms, metadata_store.enums)

    required_tables = _required_tables(matched_metrics, matched_dimensions, matched_enums)
    if "付款记录" in user_question or "最近" in user_question:
        required_tables.add("payment")

    join_paths = _find_join_paths(required_tables, metadata_store.joins)
    for path in join_paths:
        for join in path.get("joins", []):
            required_tables.add(join.get("left_table", ""))
            required_tables.add(join.get("right_table", ""))
    required_tables.discard("")

    relevant_ddl = _extract_relevant_ddl(metadata_store.ddl_text, required_tables)
    relevant_examples = _match_examples(user_question, metadata_store.query_examples)

    return RetrievedContext(
        matched_metrics=matched_metrics[:5],
        matched_dimensions=matched_dimensions[:8],
        matched_enums=matched_enums[:8],
        required_tables=sorted(required_tables),
        join_paths=join_paths,
        relevant_ddl=relevant_ddl,
        relevant_examples=relevant_examples,
        sql_rules=metadata_store.sql_rules,
        permissions=metadata_store.permissions,
        sensitive_fields=metadata_store.sensitive_fields,
        sql_dialect=metadata_store.sql_dialect,
    )


def _expanded_terms(
    question: str,
    understanding: QueryUnderstanding,
    synonyms: dict[str, Any],
) -> list[str]:
    raw_terms = [question, *understanding.metric_mentions, *understanding.dimension_mentions]
    for item in understanding.filter_mentions:
        raw_terms.extend(str(v) for v in item.values())
    terms = set()
    for raw in raw_terms:
        for token in _tokenize(str(raw)):
            terms.add(token)
            for key, values in synonyms.items():
                candidates = values if isinstance(values, list) else [values]
                all_words = [key, *[str(v) for v in candidates]]
                if token in [_norm(v) for v in all_words]:
                    terms.update(_norm(v) for v in all_words if v)
    return [t for t in terms if t]


def _match_items(
    query_terms: list[str],
    items: list[dict[str, Any]],
    item_type: str,
    question: str,
) -> list[dict[str, Any]]:
    scored: list[tuple[int, dict[str, Any]]] = []
    question_norm = _norm(question)
    for item in items:
        texts = [str(item.get("name", "")), str(item.get("description", ""))]
        texts.extend(str(alias) for alias in item.get("aliases", []) or [])
        texts.extend(str(item.get(k, "")) for k in ("formula", "expression", "column", "table", "source_table"))
        haystack = " ".join(_norm(t) for t in texts if t)
        score = 0
        for term in query_terms:
            if term and term in haystack:
                score += 100
            else:
                score = max(score, fuzz.partial_ratio(term, haystack))
        score += _semantic_hint_score(question_norm, item, item_type)
        if score >= 70:
            enriched = dict(item)
            enriched["_match_score"] = score
            scored.append((score, enriched))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in scored]


def _semantic_hint_score(question_norm: str, item: dict[str, Any], item_type: str) -> int:
    if item_type == "metric":
        formula = _norm(str(item.get("formula", "")) + " " + " ".join(item.get("filters", []) or []))
        source = _norm(str(item.get("source_table", "")))
        score = 0
        for keywords, signatures in KEYWORD_METRIC_HINTS:
            if any(_norm(k) in question_norm for k in keywords):
                if any(_norm(sig) in formula or _norm(sig) in source for sig in signatures):
                    score += 120
        if "PG13" in question_norm or "PG-13" in question_norm:
            if "COUNT(film.film_id)".lower() in formula.lower():
                score += 120
        return score

    expression = _norm(str(item.get("expression", "")))
    score = 0
    for keywords, signatures in KEYWORD_DIMENSION_HINTS:
        if any(_norm(k) in question_norm for k in keywords):
            if any(_norm(sig) in expression for sig in signatures):
                score += 110
    return score


def _match_enums(question: str, query_terms: list[str], enums: list[dict[str, Any]]) -> list[dict[str, Any]]:
    question_norm = _norm(question)
    matched = []
    for item in enums:
        values = item.get("values", [])
        text = _norm(" ".join([str(item), *[str(v) for v in values]]))
        if any(term in text for term in query_terms) or "pg13" in question_norm and "pg-13" in text:
            matched.append(dict(item))
    if ("pg13" in question_norm or "pg-13" in question_norm) and not matched:
        matched.append({"table": "film", "column": "rating", "value": "PG-13"})
    if "活跃" in question:
        matched.append({"table": "customer", "column": "active", "value": 1})
    if "未归还" in question or "未还" in question:
        matched.append({"table": "rental", "column": "return_date", "operator": "IS NULL"})
    return matched


def _required_tables(
    metrics: list[dict[str, Any]],
    dimensions: list[dict[str, Any]],
    enums: list[dict[str, Any]],
) -> set[str]:
    tables = set()
    for metric in metrics:
        if metric.get("source_table"):
            tables.add(metric["source_table"])
        tables.update(_extract_tables(str(metric.get("formula", ""))))
    for dimension in dimensions:
        if dimension.get("table"):
            tables.add(dimension["table"])
        tables.update(_extract_tables(str(dimension.get("expression", ""))))
    for enum in enums:
        if enum.get("table"):
            tables.add(enum["table"])
    return tables


def _find_join_paths(required_tables: set[str], joins: list[dict[str, Any]]) -> list[dict[str, Any]]:
    tables = sorted(required_tables)
    if len(tables) <= 1:
        return []
    graph: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for join in joins:
        left = join.get("left_table")
        right = join.get("right_table")
        if not left or not right:
            continue
        graph.setdefault(left, []).append((right, join))
        graph.setdefault(right, []).append((left, join))

    paths = []
    connected = {tables[0]}
    for target in tables[1:]:
        path = _bfs_join_path(next(iter(connected)), target, graph)
        if path:
            paths.append({"from": path[0]["left_table"], "to": target, "joins": path})
            for join in path:
                connected.add(join["left_table"])
                connected.add(join["right_table"])
    return paths


def _bfs_join_path(start: str, target: str, graph: dict[str, list[tuple[str, dict[str, Any]]]]) -> list[dict[str, Any]]:
    queue = deque([(start, [])])
    seen = {start}
    while queue:
        node, path = queue.popleft()
        if node == target:
            return path
        for nxt, join in graph.get(node, []):
            if nxt in seen:
                continue
            seen.add(nxt)
            queue.append((nxt, [*path, join]))
    return []


def _extract_relevant_ddl(ddl_text: str, tables: set[str]) -> str:
    if not ddl_text or not tables:
        return ""
    chunks = []
    for table in sorted(tables):
        pattern = re.compile(
            rf"CREATE\s+TABLE\s+`?{re.escape(table)}`?\s*\(.*?\)\s*COMMENT=.*?;",
            flags=re.I | re.S,
        )
        match = pattern.search(ddl_text)
        if not match:
            pattern = re.compile(rf"CREATE\s+TABLE\s+`?{re.escape(table)}`?\s*\(.*?;\s*", flags=re.I | re.S)
            match = pattern.search(ddl_text)
        if match:
            chunks.append(match.group(0).strip())
    return "\n\n".join(chunks)


def _match_examples(question: str, examples: list[dict[str, Any]]) -> list[dict[str, Any]]:
    scored = []
    question_norm = _norm(question)
    for example in examples:
        text = _norm(" ".join(str(v) for v in example.values()))
        score = fuzz.partial_ratio(question_norm, text)
        if score >= 45:
            scored.append((score, example))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [example for _, example in scored[:3]]


def _extract_tables(expression: str) -> set[str]:
    return set(re.findall(r"\b([a-zA-Z_][\w]*)\.", expression))


def _tokenize(text: str) -> list[str]:
    normalized = _norm(text)
    tokens = re.findall(r"[a-z0-9_\-]+|[\u4e00-\u9fff]+", normalized)
    tokens.append(normalized)
    return tokens


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())
