from __future__ import annotations

import json
import sys
from pathlib import Path

if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tabulate import tabulate

from app.workflow.pipeline import run_nl2sql


def main() -> None:
    question = sys.argv[1] if len(sys.argv) > 1 else "哪个电影类型收入最高？"
    print(f"用户问题：{question}")
    answer = run_nl2sql(question, debug=True)
    print("\n========== Final ==========")
    print("问题理解 JSON：")
    print(json.dumps(answer.understanding, ensure_ascii=False, indent=2))
    print("\n召回元数据摘要：")
    print(json.dumps(_retrieval_summary(answer.retrieved_context), ensure_ascii=False, indent=2))
    print("\nQuery Plan JSON：")
    print(json.dumps(answer.query_plan, ensure_ascii=False, indent=2))
    print("\n生成 SQL：")
    print((answer.validation or {}).get("final_sql") or (answer.generated_sql or {}).get("sql") or "")
    print("\nSQL 校验结果：")
    print(json.dumps(answer.validation, ensure_ascii=False, indent=2))
    if answer.result:
        print("\n查询结果：")
        print(tabulate(answer.result["rows"], headers=answer.result["columns"], tablefmt="github"))
    if answer.explanation:
        print("\n中文解释：")
        print(answer.explanation)
    if answer.error:
        print(f"\n错误：{answer.error}")


def _retrieval_summary(context: dict) -> dict:
    if not context:
        return {}
    return {
        "matched_metrics": [item.get("name") for item in context.get("matched_metrics", [])],
        "matched_dimensions": [item.get("name") for item in context.get("matched_dimensions", [])],
        "matched_enums": context.get("matched_enums", []),
        "required_tables": context.get("required_tables", []),
        "join_path_count": len(context.get("join_paths", [])),
        "example_count": len(context.get("relevant_examples", [])),
    }


if __name__ == "__main__":
    main()
